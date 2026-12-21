import asyncio
from bidmaster.runtime import setting
import hashlib
import re

from pydantic import BaseModel
from pymilvus import Collection, connections, MilvusClient, AnnSearchRequest, DataType, WeightedRanker
from sqlalchemy import update

from bidmaster.store import Store, Material
from bidmaster.local_models import LocalModels
from bidmaster.chunking import split_document,ChunkingFactory
from bidmaster.documents import Document,Page

COLLECTION = "bidmaster_evidence_v1"


class Evidence(BaseModel):
    key: str
    page: int
    title: str
    text: str
    source: str
    score: float


def chunks(body: str, category: str | None=None):
    strategy = ChunkingFactory.resolve(category,setting("BID_CHUNK_STRATEGY", "recursive"))
    if strategy != "fixed":
        if strategy not in {"recursive", "certificate", "section"}:
            raise ValueError("未知分块策略")
        document=Document(filename="material.pdf",pages=[
            Page(number=i,text=t) for i,t in enumerate(body.split("\f"),1)])
        for chunk in split_document(document,strategy):
            yield chunk.page,chunk.start,chunk.text
        return
    for page, text in enumerate(body.split("\f"),1):
        for offset in range(0,len(text),412):
            yield page,offset,text[offset:offset+512]
            if offset+512 >= len(text):
                break


class RetrievalService:
    def __init__(self, store: Store):
        self.store = store
        strategy = setting("BID_CHUNK_STRATEGY", "recursive")
        if strategy not in {"fixed","recursive","certificate","section"}:
            raise ValueError("未知分块策略")
        self.collection_name = store.runtime.collection + "_" + strategy + "_typed1"
        self.models = LocalModels()
        self._client = None
        self._lock = asyncio.Lock()

    def client(self) -> MilvusClient:
        if self._client is not None:
            return self._client
        if self.store.cfg["MILVUS_PORT"] != "19532":
            raise ValueError("仅允许本地测试实例")
        client = MilvusClient(uri="http://127.0.0.1:19532")
        if not client.has_collection(self.collection_name):
            schema = client.create_schema(auto_id=False,enable_dynamic_field=False)
            for field in ("id","tenant","scope","key"):
                schema.add_field(field, DataType.VARCHAR,max_length=128,is_primary=field=="id")
            schema.add_field("page",DataType.INT64)
            schema.add_field("body",DataType.VARCHAR,max_length=4096)
            schema.add_field("dense",DataType.FLOAT_VECTOR,dim=1024)
            schema.add_field("sparse",DataType.SPARSE_FLOAT_VECTOR)
            indexes = client.prepare_index_params()
            indexes.add_index("dense",index_type="HNSW",metric_type="COSINE",
                              params={"M":16,"efConstruction":128})
            indexes.add_index("sparse",index_type="SPARSE_INVERTED_INDEX",metric_type="IP")
            client.create_collection(self.collection_name,schema=schema,index_params=indexes)
        client.load_collection(self.collection_name)
        connections.connect(alias="bidmaster",host="127.0.0.1",port=19532)
        self.collection = Collection(self.collection_name, using="bidmaster")
        self._client = client
        return client

    def _index(self, docs: list[Material]) -> None:
        client = self.client()
        pieces = [(m,p,o,t) for m in docs for p,o,t in chunks(m.content,m.category) if t.strip()]
        if not pieces:
            raise ValueError("无可索引正文")
        dense, sparse = self.models.encode([m.title+" "+t for m,p,o,t in pieces])
        rows = []
        for i,(m,p,o,t) in enumerate(pieces):
            key = hashlib.sha256(f"{m.tenant}:{m.scope}:{m.key}:{p}:{o}".encode()).hexdigest()
            rows.append(dict(id=key,tenant=m.tenant,scope=m.scope,key=m.key,page=p,body=t,
                             dense=dense[i].tolist(),sparse=sparse[i]))
        client.upsert(self.collection_name,rows)
        # 查询采用 Strong 一致性，无须逐批触发持久化。

    async def index(self, tenant: str, scope: str="company", *, force: bool=False) -> int:
        async with self._lock:
            docs = [m for m in await self.store.materials(tenant, scope)
                    if m.scope==scope and (force or self.collection_name not in m.facts.get("index_collections",[]))]
            if not docs:
                return 0
            await asyncio.to_thread(self._index, docs)
            async with self.store.session.begin() as db:
                for material in docs:
                    collections=list(dict.fromkeys([*material.facts.get("index_collections",[]),self.collection_name]))
                    await db.execute(update(Material).where(Material.tenant==tenant,Material.scope==scope,
                        Material.key==material.key).values(indexed=True,facts={**material.facts,"index_collections":collections}))
            return len(docs)

    def _search(self, tenant: str, scope: str, query: str, allowed: dict, trace: list[str] | None) -> list[Evidence]:
        dense,sparse = self.models.encode([query])
        expr = f'tenant == "{tenant}" and scope in ["company","{scope}"]'
        reqs = [AnnSearchRequest([dense[0].tolist()],"dense",
                                 {"metric_type":"COSINE","params":{"ef":64}},10,expr=expr),
                AnnSearchRequest([sparse[0]],"sparse",{"metric_type":"IP","params":{}},10,expr=expr)]
        self.client()
        # PyMilvus 2.4 的 SequenceIterator 在 Python 3.13 嵌套迭代失败，用公开的结果索引。
        hits = self.collection.hybrid_search(reqs,WeightedRanker(0.7,0.3),limit=10,
                output_fields=["scope","key","body","page"],consistency_level="Strong")[0]
        valid = []
        for index in range(len(hits)):
            e = hits[index].to_dict()["entity"]
            doc = allowed.get((e["scope"],e["key"]))
            if doc and any(p==e["page"] and t==e["body"] for p,_,t in chunks(doc.content,doc.category)):
                valid.append((doc,e))
        if trace is not None:
            trace.extend(d.key for d,e in valid)
        scores = self.models.rerank(query,[d.title+" "+e["body"] for d,e in valid])
        results = [Evidence(key=d.key,title=d.title,source=d.path,page=e["page"],text=e["body"],score=s)
                   for (d,e),s in zip(valid,scores,strict=True)]
        return sorted(results,key=lambda r:r.score,reverse=True)[:3]

    async def search(self, tenant: str, scope: str, query: str, *, trace: list[str] | None = None) -> list[Evidence]:
        if not all(re.fullmatch(r"[a-zA-Z0-9_-]{1,128}",s) for s in (tenant,scope)):
            raise ValueError("无效检索范围")
        if not query.strip():
            return []
        docs = await self.store.materials(tenant,scope)
        allowed = {(m.scope,m.key):m for m in docs if self.collection_name in m.facts.get("index_collections",[])}
        if not allowed:
            return []
        async with self._lock:
            return await asyncio.to_thread(self._search, tenant,scope,query,allowed,trace)


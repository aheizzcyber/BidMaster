"""单进程编排。图只存可序列化数据，业务版本和审核日志独立保存。"""
import asyncio
from hashlib import sha256
from datetime import datetime, timezone
from typing import TypedDict
from functools import partial
from uuid import uuid4

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, interrupt
from psycopg import OperationalError
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from psycopg.conninfo import make_conninfo
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from bidmaster import parse_review
from bidmaster.agents import parse, match, proposal, audit
from pydantic import ValidationError
from bidmaster.documents import Document
from bidmaster.store import Base, Store
from bidmaster.rules import advise, ensure_formal_ready


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(primary_key=True)
    workflow_id: Mapped[str] = mapped_column(unique=True)
    tenant: Mapped[str]
    owner: Mapped[str]
    reviewer: Mapped[str]
    stage: Mapped[str]
    version: Mapped[int]
    payload: Mapped[dict] = mapped_column(JSONB)


class ModelResult(Base):
    __tablename__ = "model_results"
    job_id: Mapped[str] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(primary_key=True)
    response: Mapped[dict] = mapped_column(JSONB)


class ParsedBatchCache(Base):
    __tablename__ = "parsed_batch_cache"
    tenant: Mapped[str] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(primary_key=True)
    response: Mapped[dict] = mapped_column(JSONB)


class Snapshot(Base):
    __tablename__ = "snapshots"
    job_id: Mapped[str] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    stage: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSONB)


class Event(Base):
    __tablename__ = "events"
    seq: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(index=True)
    data: Mapped[dict] = mapped_column(JSONB)


class State(TypedDict):
    id: str
    stage: str
    version: int
    payload: dict


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Workflow:
    def __init__(self, store: Store, invoke, retrieval=None, *, source: str = "fixture"):
        self.source = source
        self.store = store
        self.retrieval = retrieval
        self.invoke = invoke
        self.locks = {}
        self.event_lock = asyncio.Lock()

    async def __aenter__(self):
        await self.store.initialize()
        cfg = self.store.cfg
        dsn = make_conninfo(host="127.0.0.1",port=5434,dbname=cfg["DB_NAME"],user=cfg["DB_USER"],
                            password=cfg["DB_PASSWORD"],options="-c search_path=bidmaster")
        self.pool = AsyncConnectionPool(
            dsn, min_size=1, max_size=4, open=False, timeout=8,
            check=AsyncConnectionPool.check_connection,
            kwargs={"autocommit":True,"prepare_threshold":0,"row_factory":dict_row},
        )
        await self.pool.open()
        saver = AsyncPostgresSaver(self.pool)
        try:
            await saver.setup()
        except BaseException:
            await self.pool.close()
            raise
        flow = StateGraph(State)
        for name,func in [("parse",self.extract),("match",self.assess),("risk",self.risk_review),
                          ("generate",self.generate),("audit",self.audit),("final",self.final_review)]:
            flow.add_node(name,func)
        flow.add_edge(START,"parse")
        flow.add_node("parse_review",self.review_parse)
        for node in ("parse","parse_review"):
            flow.add_conditional_edges(node,lambda state:"parse_review" if state["stage"]=="WAITING_PARSE_REVIEW" else "match")
        flow.add_conditional_edges("match",lambda s:"risk" if s["stage"]=="WAITING_RISK_REVIEW" else "generate")
        flow.add_conditional_edges("risk",lambda s:{"CANCELLED":END,"MATCHING":"match","WAITING_RISK_REVIEW":"risk"}.get(s["stage"],"generate"))
        flow.add_edge("generate","audit")
        flow.add_edge("audit","final")
        flow.add_conditional_edges("final",lambda s: {"GENERATING":"generate","WAITING_PARSE_REVIEW":"parse_review"}.get(s["stage"],END))
        self.graph = flow.compile(checkpointer=saver)
        return self

    async def __aexit__(self,*exc):
        await self.pool.close()

    async def health(self) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("SELECT 1 FROM checkpoints LIMIT 1")
        async with self.store.session() as db:
            await db.execute(select(Job.id).limit(1))

    async def create(self, doc: Document, owner: str) -> Job:
        from bidmaster.company import read_profile
        company = (await read_profile(self.store,self.store.tenant)).model_dump()
        knowledge_materials=len(await self.store.materials(self.store.tenant))
        job = Job(id=uuid4().hex,workflow_id=uuid4().hex,owner=owner,reviewer="reviewer",tenant=self.store.tenant,
                  stage="CREATED",version=0,payload=dict(created_by=owner,knowledge_materials=knowledge_materials,source=self.source,company=company,document=doc.model_dump(),history=[],created=now()))
        async with self.store.session.begin() as db:
            db.add(job)
            db.add(Event(job_id=job.id,data=dict(stage=job.stage,time=now())))
        return job

    async def get(self, key: str) -> Job:
        async with self.store.session() as db:
            job = await db.get(Job,key)
            if not job or job.tenant!=self.store.tenant:
                raise LookupError("项目不存在")
            return job

    async def save(self,state: State,stage: str,**updates) -> State:
        payload = {**state["payload"],**updates,"updated":now()}
        payload.pop("error",None)
        async with self.store.session.begin() as db:
            job = await db.get(Job,state["id"],with_for_update=True)
            version = state["version"]+1
            if job.version>=version:
                snap = await db.get(Snapshot,(job.id,version))
                return dict(id=job.id,stage=snap.stage,payload=snap.payload,version=version)
            job.version,job.stage,job.payload = version,stage,payload
            db.add(Event(job_id=job.id,data=dict(stage=stage,time=now(),version=version)))
            db.add(Snapshot(job_id=job.id,version=version,stage=stage,payload=payload))
        return dict(id=state["id"],stage=stage,payload=payload,version=version)

    async def emit(self, job_id: str, stage: str, **data):
        async with self.event_lock, self.store.session.begin() as db:
            db.add(Event(job_id=job_id,data=dict(stage=stage,time=now(),**data)))

    async def extract(self,state: State):
        state = await self.save(state,"PARSING")
        await self.emit(state["id"],"PARSING",node="条款提取",pages=len(state["payload"]["document"]["pages"]))
        async def progress(index:int,total:int,page:int) -> None:
            await self.emit(state["id"],"PARSING",node="解析批次",count=index+1,total=total,page=page)

        parser=parse.build_graph(self.resumable(state),tolerant=True,progress=progress)
        result=await parser.ainvoke(dict(document=Document(**state["payload"]["document"]),document_id=state["id"]))
        data={**state["payload"],"batches":[b.model_dump() for b in result["batches"]]}
        fields=parse_review.resolve(data,state["id"],{})
        for problem in fields["problems"]:
            await self.emit(state["id"],"PARSING",node="需要复核",**problem)
        return await self.save(state,"WAITING_PARSE_REVIEW" if fields["problems"] else "MATCHING",**fields)

    async def review_parse(self,state:State) -> State:
        answer=interrupt({"stage":state["stage"],"version":state["version"]})
        data=state["payload"]
        if answer["action"]=="retry_batch":
            index=answer["batch"]
            group=data["batch_pages"][index]
            pages=[p for p in data["document"]["pages"] if p["number"] in group]
            import json
            try:
                result=await self.resumable(state)(parse.PROMPT+json.dumps(pages,ensure_ascii=False),parse.Batch)
            except (ValidationError,RuntimeError,TimeoutError):
                await self.emit(state["id"],"WAITING_PARSE_REVIEW",node="本批重试格式异常",count=index+1)
                return await self.save(state,"WAITING_PARSE_REVIEW",history=data["history"]+[answer])
            try:
                fields=parse_review.resolve(data,state["id"],{**answer,"correction":result.model_dump()})
            except ValueError:
                await self.emit(state["id"],"WAITING_PARSE_REVIEW",node="重试结果未通过校验，保留原批次",count=index+1)
                return await self.save(state,"WAITING_PARSE_REVIEW",history=data["history"]+[answer])
            answer={**answer,"correction":result.model_dump()}
        else:
            fields=parse_review.resolve(data,state["id"],answer)
        stage="MATCHING" if answer["action"] in {"confirm_parse","continue_parse"} else "WAITING_PARSE_REVIEW"
        return await self.save(state,stage,history=data["history"]+[answer],**fields)

    def resumable(self, state: State):
        """同一项目版本内复用成功的条款和章节，修改意见或证据改变后重新调用。"""
        async def call(prompt: str, schema):
            import json
            identity={"schema":schema.model_json_schema(),"prompt":prompt,"version":"cplus-2",
                "provider":self.invoke.__class__.__name__,"mode":getattr(self.invoke,"mode","fixture"),
                "local_model":getattr(getattr(self.invoke,"local",None),"model",None),
                "policy":state["payload"].get("model_policy",{}),
                "document":state["payload"].get("document",{}).get("fingerprint","")}
            digest = sha256(json.dumps(identity,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            key = (state["id"], state["version"], digest)
            async with self.store.session() as db:
                saved = await db.get(ModelResult, key)
                if saved:
                    return schema.model_validate(saved.response)
            share_batch=schema.__name__=="Batch" and state["stage"]=="PARSING" and self.source in {"deepseek","cache_fixture"}
            owner=state["payload"].get("created_by") or (await self.get(state["id"])).owner
            cache_key=(self.store.tenant,owner,digest)
            if share_batch:
                async with self.store.session() as db:
                    cached=await db.get(ParsedBatchCache,cache_key)
                    if cached:
                        await self.emit(state["id"],state["stage"],node="复用招标解析批次",cached=True)
                        return schema.model_validate(cached.response)
            from bidmaster.model_router import current_policy,current_trace
            policy=dict(state["payload"].get("model_policy",{"sensitivity":"internal"}))
            if schema.__name__!="Batch":
                policy["sensitivity"]=state["payload"].get("evidence_policy","internal")
                company=state["payload"].get("company",{})
                if any(company.get(field) for field in ("introduction","businesses","products","regions")):
                    policy["sensitivity"]="internal"
            token=current_policy.set(policy)
            trace=[]
            trace_token=current_trace.set(trace)
            try:
                response = await self.invoke(prompt, schema)
            finally:
                current_policy.reset(token)
                current_trace.reset(trace_token)
                for metric in trace:
                    await self.emit(state["id"],state["stage"],node="模型任务",schema=schema.__name__,**metric)
            async with self.store.session.begin() as db:
                db.add(ModelResult(job_id=key[0], version=key[1], fingerprint=digest,
                                   response=response.model_dump(mode="json")))
            if share_batch:
                source_pages={p["number"]:"".join(p["text"].split()) for p in state["payload"]["document"]["pages"]}
                grounded=bool(response.items) and not response.failed and all(
                    "".join(item.quote.split()) in source_pages.get(item.page,"") and bool(item.quote.strip()) for item in response.items)
                if grounded:
                    from sqlalchemy.dialects.postgresql import insert
                    async with self.store.session.begin() as db:
                        await db.execute(insert(ParsedBatchCache).values(
                            tenant=cache_key[0],owner=cache_key[1],fingerprint=cache_key[2],
                            response=response.model_dump(mode="json")).on_conflict_do_nothing())
            return response
        return call

    async def assess(self,state: State):
        data = state["payload"]
        rows = [parse.Requirement(**r) for r in data["requirements"]]
        target = data.get("rematch")
        if target:
            rows = [r for r in rows if r.requirement_id==target]
        docs = await self.store.materials(self.store.tenant,state["id"])
        if any(d.facts.get("sensitivity","internal")!="public" for d in docs):
            from bidmaster.model_router import current_policy
            current_policy.set({"sensitivity":"internal"})
        await self.emit(state["id"],"MATCHING",node="SQL 企业事实核验",total=len(rows))
        state={**state,"payload":{**state["payload"],"evidence_policy":
            "public" if docs and all(d.facts.get("sensitivity")=="public" for d in docs) else "internal"}}
        matcher = match.build_graph(self.retrieval, self.resumable(state))
        result = await matcher.ainvoke(dict(progress=partial(self.emit,state["id"]),requirements=rows,materials=docs,tenant=self.store.tenant,scope=state["id"],
            deadline=data.get("proposed_deadline") or parse.deadline_for(data["project"], [p["text"] for p in data["document"]["pages"]])))
        matches = result["matches"]
        changed = {m.requirement_id:m for m in matches}
        if target:
            matches = [changed.get(m["requirement_id"],match.Finding(**m)) for m in data["matches"]]
        from bidmaster.scoring import summarize
        scores=summarize(data["requirements"],[m.model_dump(mode="json") for m in matches],data.get("score_weights"))
        levels = [m.level for m in matches]
        stage = "WAITING_RISK_REVIEW"
        return await self.save(state,stage,evidence_policy="public" if docs and all(d.facts.get("sensitivity")=="public" for d in docs) else "internal",scores=scores,rematch=None,recomputed=list(changed),matches=[m.model_dump(mode="json") for m in matches],advice="局部核验，无法判定整份文件" if data["document"].get("partial") else advise(levels))

    async def risk_review(self,state: State):
        answer = interrupt({"stage":state["stage"],"version":state["version"]})
        if answer["action"]=="set_weights":
            from bidmaster.scoring import WeightSource,validate_weights,summarize
            weights=validate_weights([WeightSource(**v) for v in answer["weights"]],state["payload"]["document"])
            scores=summarize(state["payload"]["requirements"],state["payload"]["matches"],weights)
            return await self.save(state,"WAITING_RISK_REVIEW",score_weights=weights,scores=scores,
                history=state["payload"]["history"]+[answer])
        stage = {"cancel":"CANCELLED","rematch":"MATCHING","accept":"GENERATING"}[answer["action"]]
        return await self.save(state,stage,rematch=answer.get("target") if stage=="MATCHING" else None,
                               history=state["payload"]["history"]+[answer])

    async def generate(self,state: State):
        data = state["payload"]
        params = {}
        if data.get("redo"):
            title = data["redo"]
            params = dict(chapters={k:proposal.Draft(**v) for k,v in data["chapters"].items()},
                          feedback={title:data["history"][-1]["reason"]},targets=[title])
            if data["history"][-1]["action"]=="edit":
                params["manual"]=True
                for name, text in data["history"][-1].get("edits",{}).items():
                    params["chapters"][name].plan=text
                params["chapters"][title].plan=data["history"][-1]["body"]
                params["targets"]=[]
        writer = proposal.build_graph(self.resumable(state),phase="generate")
        result = await writer.ainvoke(dict(**params,company=data.get("company",{}),project=data["project"],progress=partial(self.emit,state["id"]),requirements=[parse.Requirement(**r) for r in data["requirements"]],
            matches=[match.Finding(**m) for m in data["matches"]]))
        return await self.save(state,"REVIEWING",redo=None,
            manual=bool(params.get("manual")),chapters={k:v.model_dump() for k,v in result["chapters"].items()})

    async def audit(self,state: State):
        data=state["payload"]
        await self.emit(state["id"],"REVIEWING",node="独立风险审查Agent")
        reviewer=audit.build_graph(self.resumable(state))
        result=await reviewer.ainvoke(dict(
            company=data.get("company",{}),project=data["project"],progress=partial(self.emit,state["id"]),
            requirements=[parse.Requirement(**r) for r in data["requirements"]],
            matches=[match.Finding(**m) for m in data["matches"]],
            chapters={k:proposal.Draft(**v) for k,v in data["chapters"].items()},
            manual=data.get("manual",False)))
        return await self.save(state,"WAITING_FINAL_REVIEW",issues=result.get("issues",{}),
            revisions=result.get("revisions",[]),chapters={k:v.model_dump() for k,v in result["chapters"].items()})

    async def final_review(self,state: State):
        answer = interrupt({"stage":state["stage"],"version":state["version"]})
        if answer["action"]=="reopen_parse":
            return await self.save(state,"WAITING_PARSE_REVIEW",history=state["payload"]["history"]+[answer])
        redo = answer["action"] in ("return","edit")
        return await self.save(state,"GENERATING" if redo else "COMPLETED",
                               redo=answer.get("target") if redo else None,
                               history=state["payload"]["history"]+[answer])

    async def run(self,key: str,decision: dict | None=None,actor: str="") -> Job:
        from bidmaster.model_router import current_policy
        job=await self.get(key)
        token=current_policy.set(job.payload.get("model_policy",{"sensitivity":"internal"}))
        try:
            return await self._run(key,decision,actor)
        finally:
            current_policy.reset(token)

    async def _run(self,key: str,decision: dict | None=None,actor: str="") -> Job:
        async with self.locks.setdefault(key,asyncio.Lock()):
            job = await self.get(key)
            config = {"configurable":{"thread_id":job.workflow_id}}
            arg = None
            if decision:
                action = decision["action"]
                if not decision.get("reason","").strip():
                    raise ValueError("请填写操作原因")
                if action in parse_review.ACTIONS:
                    parse_review.validate_action(job,decision,actor)
                elif actor != job.reviewer and not (action=="edit" and actor==job.owner=="engineer") and not (action=="rematch" and actor in {job.owner,"admin"}):
                    raise PermissionError("仅指定审核人可审批")
                if any(all(h.get(k)==v for k,v in decision.items()) for h in job.payload["history"]):
                    return job
                if decision["version"]!=job.version:
                    raise ValueError("版本冲突")
                allowed = {"WAITING_PARSE_REVIEW":parse_review.ACTIONS,"WAITING_RISK_REVIEW":{"accept","cancel","rematch","set_weights"},"WAITING_FINAL_REVIEW":{"approve","return","edit","reopen_parse"}}
                if decision["action"] not in allowed.get(job.stage,set()):
                    raise ValueError("当前状态不可操作")
                if action in ("return","edit") and decision.get("target") not in proposal.TITLES:
                    raise ValueError("未知章节")
                if action=="edit":
                    changes=decision.get("edits",{})
                    if decision["target"] in changes or any(
                        name not in proposal.TITLES or not text.strip() or len(text)>12000
                        for name,text in {**changes,decision["target"]:decision.get("body","")}.items()
                    ):
                        raise ValueError("修订章节或正文无效")
                if action=="rematch" and decision.get("target") not in {r["requirement_id"] for r in job.payload["requirements"]}:
                    raise ValueError("未知条款")
                if action=="set_weights":
                    from bidmaster.scoring import WeightSource,validate_weights,summarize
                    weights=validate_weights([WeightSource(**v) for v in decision.get("weights") or []],job.payload["document"])
                    if not weights:
                        raise ValueError("请填写权重及原文依据")
                    summarize(job.payload["requirements"],job.payload["matches"],weights)
                if action=="approve":
                    ensure_formal_ready(job.payload)
                arg = Command(resume={**decision,"actor":actor,"time":now()})
            elif job.stage=="CREATED" or (job.stage=="FAILED" and job.version==0):
                arg = dict(id=key,version=0,payload=job.payload,stage=job.stage)
            elif job.stage in {"COMPLETED","CANCELLED"}:
                return job
            try:
                await self.graph.ainvoke(arg,config)
            except OperationalError:
                # 连接池负责替换断开的连接。只从已提交的断点重试一次。
                await self.pool.check()
                await self.health()
                checkpoint=await self.graph.aget_state(config)
                if checkpoint.values:
                    if not checkpoint.next:
                        return await self.get(key)
                    waiting=any(task.interrupts for task in checkpoint.tasks)
                    if waiting and (not decision or checkpoint.values["version"]!=decision["version"]):
                        return await self.get(key)
                    if not waiting:
                        arg=None
                await self.graph.ainvoke(arg,config)
            return await self.get(key)

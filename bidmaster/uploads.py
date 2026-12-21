"""本地预检与上传。页号始终对应源文件。"""
import asyncio
from hashlib import sha256
import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import HTTPException, UploadFile

from bidmaster.documents import Document, parse_document
from bidmaster.store import ROOT


def limits(config: dict) -> dict:
    defaults = {"project_mb":100,"material_mb":100,"project_pages":300,"material_pages":1500}
    return {k:max(1,int(os.getenv("BID_"+k.upper(),config.get("BID_"+k.upper(),v)))) for k,v in defaults.items()}


def select_pages(doc: Document, spec: str, limit: int) -> Document:
    total = len(doc.pages)
    numbers = set()
    for part in (spec.strip() or f"1-{total}").replace("，",",").split(","):
        match = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*",part)
        if not match:
            raise ValueError("页码格式示例 1-3,5")
        first = int(match[1])
        last = int(match[2] or match[1])
        if not 1 <= first <= last <= total:
            raise ValueError(f"页码须在 1 至 {total} 之间，起始页不能大于结束页")
        numbers.update(range(first,last+1))
    if len(numbers)>limit:
        raise ValueError(f"本次最多选择 {limit} 页，请指定范围或拆分文件")
    return doc.model_copy(update={"pages":[doc.pages[i-1] for i in sorted(numbers)],
                                  "total_pages":total,"partial":len(numbers)<total})


def batches(doc: Document):
    group = []
    size = 0
    for page in doc.pages:
        if group and (len(group)>=3 or size+len(page.text)>6000):
            yield group
            group,size = [],0
        group.append(page)
        size += len(page.text)
    if group:
        yield group


def estimate(doc: Document) -> dict:
    from bidmaster.agents.parse import PROMPT, Batch
    groups = list(batches(doc))
    overhead = len(json.dumps(Batch.model_json_schema(),ensure_ascii=False).encode())+len(PROMPT.encode())+1536
    cost = sum(2*(len(json.dumps([p.model_dump() for p in group],ensure_ascii=False).encode())+overhead)+8*4096 for group in groups)
    return {"batches":len(groups),"reserve":cost,"selected":len(doc.pages),"partial":doc.partial}


def historical(doc: Document) -> bool:
    name = Path(doc.filename).stem
    cover = re.sub(r"\s+","",doc.pages[0].text)
    return bool(re.search(r"(?:响应文件|投标文件|投标书)$",name) or
                re.search(r"(?:响应文件|投标文件).{0,100}(?:投标人|供应商)[:：]",cover))


async def receive(file: UploadFile, mb: int, destination: Path | None=None, *, cache_root: Path | None=None) -> Document:
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() != ".pdf":
        raise HTTPException(422,"请上传PDF文档")
    digest=sha256()
    size = 0
    with NamedTemporaryFile(suffix=".pdf",delete=False,dir=destination.parent if destination else None) as stream:
        path = Path(stream.name)
    try:
        with path.open("wb") as output:
            while block := await file.read(1024**2):
                digest.update(block)
                size += len(block)
                if size>mb*1024**2:
                    raise HTTPException(413,f"文件超过 {mb} MiB，请拆分后上传")
                await asyncio.to_thread(output.write,block)
        cache = cache_root / (digest.hexdigest()+"-pymupdf-v1.json") if cache_root else None
        doc=None
        if cache and cache.is_file():
            try:
                doc=Document.model_validate_json(cache.read_text(encoding="utf8")).model_copy(update={"filename":name})
            except ValueError:
                pass
        if doc is None:
            doc = await asyncio.to_thread(parse_document,name,path)
            if cache:
                cache.parent.mkdir(parents=True,exist_ok=True)
                with NamedTemporaryFile(mode="w",encoding="utf8",dir=cache.parent,delete=False) as stream:
                    stream.write(doc.model_dump_json())
                    temporary=Path(stream.name)
                temporary.replace(cache)
        doc=doc.model_copy(update={"fingerprint":digest.hexdigest()})
        if destination:
            path.rename(destination)
        return doc
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    finally:
        path.unlink(missing_ok=True)


def conflicts(text:str, materials:list) -> list[str]:
    """仅提示有结构化等级的同名资质冲突，不将自述转为证明。"""
    compact="".join(text.upper().split())
    levels=dict(zip("一二三四五","12345"))
    result=[]
    for doc in materials:
        if doc.category!="certificates" or not doc.facts.get("level"):
            continue
        name="".join(doc.facts["name"].upper().split())
        found=re.findall(re.escape(name)+r"(?:认证|等级|为|达|第)*([一二三四五1-5])级",compact)
        if any(levels.get(value,value)!=str(doc.facts["level"]) for value in found):
            result.append(doc.key)
    return result

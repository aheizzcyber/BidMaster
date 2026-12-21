"""仅用于本地真实模拟项目的导出验收，无审批操作。"""
from io import BytesIO
from zipfile import ZipFile
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx
from docx import Document
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from bidmaster.api import create_app
from bidmaster.export import FILES


def verify(content: bytes, kind: str, job: dict) -> None:
    data = job["payload"]
    version = f'V{job["version"]}'
    if kind == "matrix":
        book = load_workbook(BytesIO(content))
        assert len(book.sheetnames)==4
        sheet = book["能力匹配矩阵"]
        assert version in sheet.oddHeader.center.text
        assert list(sheet.values)[1:] == [(m["requirement_id"],m["status"],m["level"],m["reason"]) for m in data["matches"]]
    elif kind == "log":
        saved = json.loads(content.decode().partition("\n\n")[2])
        assert saved["version"]==job["version"] and saved["payload"]==data
    else:
        doc = Document(BytesIO(content))
        text = "\n".join(p.text for p in doc.paragraphs)
        assert version in text and data["advice"] in text
        if kind=="proposal":
            assert len(data["chapters"])==6 and all(c["plan"] in text for c in data["chapters"].values())
            assert len(doc.tables[0].rows)==31


async def check(client: httpx.AsyncClient,key: str) -> None:
    path = "/api/projects/"+key
    job = (await client.get(path)).raise_for_status().json()
    assert job["source"]=="deepseek" and job["filename"].startswith("tender_")
    blocked = any(m["level"]=="CRITICAL" for m in job["payload"]["matches"])
    approved = job["stage"]=="COMPLETED" and not blocked
    if approved:
        data = job["payload"]
        assert not data["issues"] and data["history"][-1]["action"]=="approve"
        required = {r["requirement_id"] for r in data["requirements"] if r["mandatory"]}
        assert required <= set(data["chapters"]["关键技术响应"]["requirements"])
        for chapter in data["chapters"].values():
            allowed = {e["key"] for m in data["matches"] if m["requirement_id"] in chapter["requirements"]
                       for e in m["evidence"]}
            assert set(chapter["refs"])==allowed
        review = data["history"][-1]
        decision = {k:review[k] for k in ("action","version","reason")}
        assert (await client.post(path+"/review",json=decision)).status_code==403
        login = await client.post("/api/login",json=dict(username="reviewer",demo=True))
        auth = {"Authorization":"Bearer "+login.raise_for_status().json()["token"]}
        response = await client.post(path+"/review",json=decision,headers=auth)
        assert response.raise_for_status().json()["version"]==job["version"]
        assert (await client.get(path)).json()["payload"]["history"]==data["history"]
    records = {}
    for kind in [*FILES,"all"]:
        params = dict(version=job["version"],formal=True,kinds=kind)
        assert (await client.get(path+"/export",params=params,headers={"Authorization":""})).status_code==401
        start = time.perf_counter()
        r = await client.get(path+"/export",params=params)
        records[kind] = [r.status_code,round(time.perf_counter()-start,3)]
        if not approved:
            assert r.status_code == 409
            continue
        assert r.status_code==200
        if kind=="all":
            with ZipFile(BytesIO(r.content)) as bundle:
                assert len(bundle.namelist())==5
                for file,suffix in FILES.items():
                    name, = [n for n in bundle.namelist() if n.endswith(suffix)]
                    verify(bundle.read(name),file,job)
        else:
            verify(r.content,kind,job)
        assert (await client.get(path+"/export",params={**params,"version":job["version"]-1})).status_code==409
    print(key,job["stage"],records)
    (ROOT/f"docs/export-{key}-v{job['version']}.json").write_text(json.dumps(records,indent=2),encoding="utf8")


async def main() -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://127.0.0.1") as client:
            login = await client.post("/api/login",json=dict(username="engineer",demo=True))
            client.headers["Authorization"]="Bearer "+login.raise_for_status().json()["token"]
            for key in sys.argv[1:]:
                await check(client,key)


if __name__=="__main__":
    asyncio.run(main(),loop_factory=asyncio.SelectorEventLoop)


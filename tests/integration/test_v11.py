import asyncio
import sys
import pytest

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from bidmaster.store import Store
from bidmaster.workflow import Workflow


@pytest.mark.asyncio
async def test_disconnected_checkpoint():
    store = Store()
    try:
        async with Workflow(store,None) as wf:
            async with wf.pool.connection() as conn:
                await conn.close()
            await wf.health()
            assert await wf.graph.checkpointer.aget_tuple({"configurable":{"thread_id":"health-probe"}}) is None
    finally:
        await store.close()


def test_history_is_reference_only():
    from fastapi.testclient import TestClient
    from bidmaster.api import create_app
    from pathlib import Path
    from test_workflow import fake_model
    with TestClient(create_app(fake_model),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as client:
        token=client.post("/api/login",json={"username":"admin","demo":True}).json()["token"]
        client.headers["Authorization"]="Bearer "+token
        files={"file":("响应文件.pdf",Path("frontend/tests/sample.pdf").read_bytes())}
        assert client.get("/api/health").status_code==200
        assert client.post("/api/preflight",files=files).json()["history"]
        assert client.post("/api/projects",files=files).status_code==422
        item=client.post("/api/materials",files=files).json()
        assert item["category"]=="history"
        assert client.post("/api/materials/"+item["key"]+"/confirm").status_code==409


@pytest.mark.asyncio
async def test_partial_review():
    from bidmaster.documents import Document, Page
    from test_workflow import fake_model
    calls=[]
    async def model(prompt,schema):
        calls.append(1)
        result=await fake_model(prompt,schema)
        if schema.__name__=="Batch":
            result.items[1].quote="原文没有的句子"
        return result
    db=Store()
    try:
        async with Workflow(db,model) as wf:
            doc=Document(filename="x.pdf",pages=[Page(number=9,text="响应文件提交截止时间：2026年12月31日。须具备CMMI五级认证，否则投标无效。须具备有效的ISO 9001认证。补充要求。")])
            job=await wf.create(doc,"engineer")
            paused=await wf.run(job.id)
            assert paused.stage=="WAITING_PARSE_REVIEW"
            body=dict(action="confirm_parse",reason="核对原文",version=paused.version,deadline="2026-12-31")
            with pytest.raises(PermissionError):
                await wf.run(job.id,body,"engineer")
            with pytest.raises(ValueError):
                await wf.run(job.id,body,"reviewer")
            batch=paused.payload["batches"][0]
            batch["items"][1]["quote"]="须具备有效的ISO 9001认证。"
            for item in batch["items"]:
                item["page"]=9
            final=await wf.run(job.id,{**body,"batch":0,"correction":batch},"reviewer")
            assert final.stage=="WAITING_RISK_REVIEW" and len(calls)==1
    finally:
        await db.close()

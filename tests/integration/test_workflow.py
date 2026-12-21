import asyncio
import sys
from pathlib import Path
import pytest
from bidmaster.documents import Document, Page
from bidmaster.store import Store

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


async def fake_model(prompt,schema):
    if schema.__name__=="Batch":
        return schema(project={"截止日期":"2026-12-31"},items=[
            dict(title="认证",category="资格要求",quote="须具备CMMI五级认证，否则投标无效。",
                 page=1,mandatory=True,veto_quote="否则投标无效"),
            dict(title="质量",category="资格要求",quote="须具备有效的ISO 9001认证。",
                 page=1,mandatory=True)])
    if schema.__name__=="Draft":
        return schema(plan="建议补充认证资料",refs=["CERT-001"],requirements=["REQ-001","REQ-002"])
    if schema.__name__=="Audit":
        return schema(issues=[])
    raise AssertionError(schema)


@pytest.mark.asyncio
async def test_restart():
    from bidmaster.workflow import Workflow
    store = Store()
    try:
        async with Workflow(store,fake_model) as app:
            doc = Document(filename="demo.pdf",pages=[Page(number=1,text="须具备CMMI五级认证，否则投标无效。须具备有效的ISO 9001认证。")])
            job = await app.create(doc, "engineer")
            result = await app.run(job.id)
            assert result.stage=="WAITING_RISK_REVIEW"
            assert result.payload["advice"]=="不建议投标"
        async with Workflow(store,fake_model) as app:
            action = dict(action="accept",version=result.version,reason="内部评估")
            final = await app.run(job.id,action,"reviewer")
            assert final.stage=="WAITING_FINAL_REVIEW"
            assert final.payload["advice"]=="不建议投标"
            assert len(final.payload["chapters"])==6
            again = await app.run(job.id,action,"reviewer")
            assert again.version==final.version
            with pytest.raises(ValueError,match="关键风险"):
                await app.run(job.id,dict(action="approve",version=final.version,reason="内部确认"),"reviewer")
            unchanged=await app.get(job.id)
            assert unchanged.stage=="WAITING_FINAL_REVIEW"
            assert len(unchanged.payload["history"])==1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_rework():
    from bidmaster.workflow import Workflow
    store = Store()
    try:
        async with Workflow(store,fake_model) as app:
            doc = Document(filename="redo.pdf",pages=[Page(number=1,text="须具备CMMI五级认证，否则投标无效。须具备有效的ISO 9001认证。")])
            job = await app.create(doc,"engineer")
            risk = await app.run(job.id)
            redo = await app.run(job.id,dict(action="rematch",target="REQ-001",version=risk.version,reason="核对最新证据"),"engineer")
            assert redo.stage=="WAITING_RISK_REVIEW"
            assert redo.payload["recomputed"]==["REQ-001"]
            assert redo.payload["matches"][1]==risk.payload["matches"][1]
            final = await app.run(job.id,dict(action="accept",version=redo.version,reason="仅内部"),"reviewer")
            returned = await app.run(job.id,dict(action="return",target="总体技术方案",version=final.version,reason="补充技术路线"),"reviewer")
            assert returned.stage=="WAITING_FINAL_REVIEW"
            assert returned.payload["history"][-1]["action"]=="return"
            assert returned.version>final.version
            edited=await app.run(job.id,dict(action="edit",target="总体技术方案",version=returned.version,
                reason="更正",body="建议以私有化方案部署",edits={"项目理解":"拟在内网使用"}),"engineer")
            assert edited.stage=="WAITING_FINAL_REVIEW"
            assert edited.payload["chapters"]["总体技术方案"]["plan"]=="建议以私有化方案部署"
            assert edited.payload["chapters"]["项目理解"]["plan"]=="拟在内网使用"
            assert edited.version>returned.version
            with pytest.raises(ValueError):
                await app.run(job.id,dict(action="approve",version=final.version,reason="旧版本"),"reviewer")
    finally:
        await store.close()


def test_fresh_process():
    import subprocess
    code = """
import sys
sys.path.insert(0,'tests/integration')
from test_workflow import *
from bidmaster.workflow import Workflow
async def main():
    store=Store()
    try:
        async with Workflow(store,fake_model) as app:
            if len(sys.argv)==1:
                doc=Document(filename="restart.pdf",pages=[Page(number=1,text="须具备CMMI五级认证，否则投标无效。须具备有效的ISO 9001认证。")])
                job=await app.create(doc,"engineer")
                result=await app.run(job.id)
                assert result.stage=="WAITING_RISK_REVIEW"
                print(job.id)
            else:
                job=await app.get(sys.argv[1])
                result=await app.run(job.id,dict(action="cancel",version=job.version,reason="放弃"),"reviewer")
                assert result.stage=="CANCELLED"
                print(result.stage)
    finally:
        await store.close()
asyncio.run(main())
"""
    cmd = [sys.executable,"-X","utf8","-c",code]
    key = subprocess.check_output(cmd,timeout=60).decode().strip().splitlines()[-1]
    assert subprocess.check_output([*cmd,key],timeout=60).strip().endswith(b"CANCELLED")

@pytest.mark.asyncio
async def test_resume_only_failed_chapter():
    from bidmaster.workflow import Workflow
    from bidmaster.agents.proposal import TITLES
    calls = []
    async def unreliable(prompt, schema):
        if schema.__name__ == "Draft":
            title = prompt.splitlines()[0]
            calls.append(title)
            if title == TITLES[-1] and calls.count(title) == 1:
                raise TimeoutError
        return await fake_model(prompt, schema)
    store = Store()
    try:
        async with Workflow(store, unreliable) as app:
            doc = Document(filename="retry.pdf", pages=[Page(number=1,text="须具备CMMI五级认证，否则投标无效。须具备有效的ISO 9001认证。")])
            job = await app.create(doc,"engineer")
            waiting = await app.run(job.id)
            with pytest.raises(TimeoutError):
                await app.run(job.id,dict(action="accept", version=waiting.version,reason="内部评估"),"reviewer")
        async with Workflow(store, unreliable) as app:
            assert (await app.run(job.id)).stage == "WAITING_FINAL_REVIEW"
            assert calls.count(TITLES[0]) == 1
            assert calls.count(TITLES[-1]) == 2
    finally:
        await store.close()

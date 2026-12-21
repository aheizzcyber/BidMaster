import asyncio
from uuid import uuid4
import pytest
from bidmaster.documents import Document,Page
from bidmaster.store import Store
from bidmaster.workflow import Workflow

@pytest.mark.asyncio
async def test_repeated_tender_reuses_model_batches_for_same_owner():
    from test_workflow import fake_model
    calls=[]
    async def invoke(prompt,schema):
        calls.append(schema.__name__)
        return await fake_model(prompt,schema)
    text="缓存测试"+uuid4().hex+"。响应文件提交截止时间2026年12月31日。须具备CMMI五级认证，否则投标无效。须具备有效的ISO 9001认证。"
    store=Store()
    try:
        async with Workflow(store,invoke,source="cache_fixture") as app:
            for name in ("原名称.pdf","改名.pdf"):
                job=await app.create(Document(filename=name,pages=[Page(number=1,text=text)]),"engineer")
                await app.run(job.id)
            assert calls.count("Batch")==1
            other=await app.create(Document(filename="另一上传人.pdf",pages=[Page(number=1,text=text)]),"admin")
            await app.run(other.id)
            assert calls.count("Batch")==2
    finally:
        await store.close()

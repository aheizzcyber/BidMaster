import pytest
from bidmaster.store import Store


@pytest.mark.asyncio
async def test_hybrid():
    from bidmaster.retrieval import RetrievalService
    store = Store()
    try:
        await store.initialize()
        service = RetrievalService(store)
        await service.index("xinglan")
        query = "企业是否已获得ISO 9001质量管理体系认证？"
        docs = await service.search("xinglan","test-project",query)
        assert len(docs)==3
        assert any(d.key=="CERT-001" and d.page==1 and "ISO 9001" in d.text for d in docs)
        assert await service.search("other","test-project",query) == []
        assert await service.search("xinglan","test-project"," ") == []
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_scoped_material():
    from bidmaster.store import Material
    from bidmaster.retrieval import RetrievalService
    from sqlalchemy.dialects.postgresql import insert
    store = Store()
    try:
        await store.initialize()
        async with store.session.begin() as db:
            await db.execute(insert(Material).values(tenant="xinglan",scope="test-only-a",
                key="scope-proof",category="test",title="北斗实验室准入证明",
                path="test/scope",content="北斗实验室准入证明仅限甲项目使用。",facts={},verified=True
                ).on_conflict_do_nothing())
        service = RetrievalService(store)
        await service.index("xinglan","test-only-a")
        async def keys(scope):
            return [h.key for h in await service.search("xinglan",scope,"北斗实验室准入证明")]
        assert "scope-proof" in await keys("test-only-a")
        assert "scope-proof" not in await keys("test-only-b")
        with pytest.raises(ValueError):
            await keys('a" or true')
    finally:
        await store.close()

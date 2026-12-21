import pytest


@pytest.mark.asyncio
async def test_seed():
    from bidmaster.store import Store
    store = Store()
    try:
        await store.initialize()
        await store.initialize()
        rows = await store.materials("xinglan")
        import json
        from bidmaster.store import ROOT
        seed = json.loads((ROOT/"data/company/records.json").read_text(encoding="utf8"))
        expected = {record["id"] for record in seed}
        rows = [r for r in rows if r.key in expected]
        assert {r.key for r in rows} == expected
        assert len(rows) == 36
        assert {r.key for r in rows if r.facts.get("sector")=="政务"} == {"CASE-001","CASE-004"}
        assert not await store.materials("other")
        assert {a.role for a in await store.users("xinglan")} == {"engineer","reviewer","admin"}
        assert not await store.users("other")
    finally:
        await store.close()

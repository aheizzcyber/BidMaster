import pytest
from types import SimpleNamespace as Row
from bidmaster.agents.parse import Requirement, Condition


def clause(**kwargs):
    return Requirement(document_id="d",filename="x.pdf",page=2,quote="近三年政务智能问答合同金额至少100万元的案例至少3个",
        requirement_id="REQ-001",title="案例",category="资格要求",mandatory=True,disqualifying=False,
        **kwargs)


@pytest.mark.asyncio
@pytest.mark.parametrize("n,complete,expected",[(4,False,"完全满足"),(2,True,"不满足"),(2,False,"证据不足")])
async def test_graph_case_count(n,complete,expected):
    from bidmaster.agents.match import build_graph
    docs = [Row(key=str(i),scope="company",title="政务智能问答",category="cases",verified=True,
        path=str(i),content="政务智能问答合同",facts=dict(sector="政务",amount=110,date="2025-01-01"))
        for i in range(n)]
    docs.append(Row(key="org",category="profiles",verified=True,content="2024至2026年案例台账完整。",
                    facts={"complete":complete}))
    req = clause(conditions=[Condition(field="case_count",op=">=",value=3)])
    result = await build_graph(None,None).ainvoke(dict(requirements=[req],materials=docs,deadline="2026-12-31"))
    m = result["matches"][0]
    assert m.status == expected
    assert len(m.evidence)==n
    assert m.requirement_id == req.requirement_id


@pytest.mark.asyncio
async def test_conflict_and_recheck():
    from bidmaster.agents.match import build_graph
    from bidmaster.retrieval import Evidence
    from unittest.mock import AsyncMock
    req = clause().model_copy(update={"quote":"须支持内网私有化部署。","title":"部署"})
    evidence = Evidence(key="P",text="支持私有化部署。",title="说明",page=1,score=0.9,source="p.pdf")
    service = Row(search=AsyncMock(return_value=[]))
    async def invoke(prompt,schema):
        return schema(status="完全满足",keys=["P"],reason="支持私有化部署。")
    graph = build_graph(service,invoke)
    state = dict(requirements=[req],materials=[],tenant="xinglan",scope="test",deadline="2026-12-31")
    assert (await graph.ainvoke(state))["matches"][0].status == "证据不足"
    service.search.return_value=[evidence]
    assert (await graph.ainvoke(state))["matches"][0].status == "完全满足"
    service.search.return_value=[evidence.model_copy(update={"key":"OTHER"})]
    assert (await graph.ainvoke(state))["matches"][0].status == "证据不足"


@pytest.mark.asyncio
async def test_hard_rules():
    from bidmaster.agents.match import build_graph
    from bidmaster.store import Store
    import json
    from pathlib import Path
    docs = [Row(**r, key=r["id"],category=r["group"],verified=True) for r in
        json.loads(Path("data/company/records.json").read_text(encoding="utf8"))]
    quotes = ["须具备CMMI五级认证，否则投标无效。","须具备有效的ISO 9001认证。","须配备至少2名高级工程师。",
              "须支持至少1000用户并发。","须提供7×24小时现场驻场服务。"]
    reqs = [clause().model_copy(update={"quote":q,"requirement_id":str(i),"disqualifying":i==0})
            for i,q in enumerate(quotes)]
    result = await build_graph(None,None).ainvoke(dict(requirements=reqs,materials=docs,deadline="2026-12-31"))
    assert [m.status for m in result["matches"]] == ["不满足","完全满足","完全满足","不满足","证据不足"]
    assert result["matches"][0].level=="CRITICAL"


@pytest.mark.asyncio
async def test_untrusted_reason_and_conflict():
    from bidmaster.agents.match import build_graph
    from bidmaster.retrieval import Evidence
    from unittest.mock import AsyncMock
    req = clause().model_copy(update={"quote":"须支持内网私有化部署。","title":"部署"})
    e = Evidence(key="a",text="支持私有化部署。",title="说明",page=1,score=.9,source="a.pdf")
    service = Row(search=AsyncMock(return_value=[e]))
    async def invoke(prompt,schema):
        if "不支持" in prompt:
            return schema(status="证据冲突",keys=["a","b"],reason="两份材料不一致")
        return schema(status="完全满足",keys=["a"],reason="公司持有不存在的证书")
    graph = build_graph(service,invoke)
    state = dict(requirements=[req],materials=[],tenant="xinglan",scope="test",deadline="2026-12-31")
    result = (await graph.ainvoke(state))["matches"][0]
    assert result.status=="证据不足" and "不存在" not in result.reason
    service.search.return_value.append(e.model_copy(update={"key":"b","text":"不支持私有化部署。"}))
    assert (await graph.ainvoke(state))["matches"][0].status=="证据冲突"

@pytest.mark.asyncio
async def test_positive_service_excerpt_cannot_prove_exclusion():
    from bidmaster.agents.match import semantic
    from bidmaster.retrieval import Evidence
    req = clause().model_copy(update={"quote":"须提供全年驻场服务。"})
    hit = Evidence(key="m",text="提供工作日远程支持。",title="服务",page=1,score=.9,source="m.pdf")
    async def reject(prompt,schema):
        return schema(status="不满足",keys=[hit.key],reason=hit.text)
    assert (await semantic(req,[hit],reject))[0]=="证据不足"
    hit.text="不提供驻场服务。"
    assert (await semantic(req,[hit],reject))[0]=="不满足"


def test_uploaded_certificate_without_attributes_uses_semantic_path():
    from datetime import date
    from bidmaster.agents.match import structured
    req=Requirement(document_id="d",filename="a.pdf",page=1,quote="须具备ISO 9001认证",
        requirement_id="R1",title="认证",category="资格要求",mandatory=True,disqualifying=False)
    material=Row(category="certificates",facts={},content="ISO 9001证书",verified=True)
    assert structured(req,[material],date(2027,1,1)) is None

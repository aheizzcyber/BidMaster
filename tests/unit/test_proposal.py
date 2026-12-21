import pytest
from collections import Counter
from bidmaster.agents.match import Finding
from bidmaster.agents.parse import Requirement
from bidmaster.retrieval import Evidence


def inputs():
    req = Requirement(document_id="p",filename="p.pdf",category="技术要求",page=1,
        quote="须私有化部署",title="部署",mandatory=True,disqualifying=False,requirement_id="R1")
    e = Evidence(key="P1",page=1,title="说明",text="支持私有化部署",source="p.pdf",score=0.9)
    match = Finding(requirement_id="R1",status="完全满足",level="LOW",reason=e.text,evidence=[e])
    return dict(requirements=[req],matches=[match])


@pytest.mark.asyncio
async def test_sections():
    from bidmaster.agents.proposal import build_graph
    calls = Counter()
    async def invoke(prompt,schema):
        calls[schema.__name__]+=1
        assert "R1" in prompt and "P1" in prompt
        if schema.__name__=="Audit":
            return schema(issues=[])
        return schema(plan="建议采用本地部署",refs=["P1"],requirements=["R1"])
    result = await build_graph(invoke).ainvoke(inputs())
    assert len(result["chapters"]) == 6
    assert not result["issues"]
    assert calls["Draft"] == 6 and calls["Audit"] >= 1


@pytest.mark.asyncio
async def test_forgery_only_repairs_one_chapter_at_most_twice():
    from bidmaster.agents.proposal import build_graph, TITLES
    calls = Counter()
    async def invoke(prompt,schema):
        if schema.__name__=="Audit":
            return schema(issues=[])
        title = next(t for t in TITLES if t in prompt.split("[{")[0])
        calls[title]+=1
        return schema(plan="拟采用内网方案",requirements=["R1"],
                      refs=["fake" if title==TITLES[0] else "P1"])
    result = await build_graph(invoke).ainvoke(inputs())
    assert calls[TITLES[0]]==3 and sum(calls.values())==8
    assert list(result["issues"])==[TITLES[0]]
    assert len(result["revisions"])==2


@pytest.mark.asyncio
async def test_unsupported_numbers_and_wrong_matrix():
    from bidmaster.agents.proposal import build_graph
    async def invoke(prompt,schema):
        if schema.__name__=="Audit":
            return schema(issues=[])
        return schema(plan="提供5000用户并发。",requirements=["R1"],refs=["P1"])
    graph = build_graph(invoke)
    result = await graph.ainvoke(inputs())
    assert len(result["issues"])==6
    wrong = inputs()
    wrong["matches"][0].requirement_id="WRONG"
    with pytest.raises(ValueError):
        await graph.ainvoke(wrong)

@pytest.mark.asyncio
async def test_review_receives_explicit_target_and_all_chapters():
    import json
    from bidmaster.agents.proposal import build_graph, TITLES
    seen = []
    async def invoke(prompt,schema):
        if schema.__name__ == "Draft":
            return schema(plan="建议采用内网部署",requirements=["R1"],refs=["P1"])
        data = json.loads(prompt.split("审查输入：",1)[1])
        assert set(data["chapters"]) == set(TITLES)
        assert data["matrix"][0]["id"] == "R1"
        assert data["chapters"][data["target"]]["refs"] == ["P1"]
        seen.append(data["target"])
        return schema(issues=[])
    await build_graph(invoke).ainvoke(inputs())
    assert seen == list(TITLES)

@pytest.mark.asyncio
async def test_repair_reads_prior_draft_and_peer_plans():
    from bidmaster.agents.proposal import build_graph,TITLES
    attempts = Counter()
    async def invoke(prompt,schema):
        if schema.__name__=="Audit":
            return schema(issues=[])
        title = prompt.splitlines()[0]
        attempts[title]+=1
        if attempts[title]>1:
            assert "初稿-"+TITLES[0] in prompt and "初稿-"+TITLES[1] in prompt
        broken = title == TITLES[0] and attempts[title]==1
        return schema(plan="初稿-"+title,requirements=["R1"],refs=["bad" if broken else "P1"])
    result = await build_graph(invoke).ainvoke(inputs())
    assert not result["issues"] and sum(attempts.values())==7

@pytest.mark.asyncio
async def test_chapter_fact_lines_are_derived_from_verified_matches():
    from bidmaster.agents.proposal import build_graph,TITLES
    async def invoke(prompt,schema):
        if schema.__name__=="Draft":
            return schema(plan="拟在内网部署",requirements=["R1"],refs=["P1"],facts=["虚构资质"])
        return schema(issues=[])
    result = await build_graph(invoke).ainvoke(inputs())
    facts = result["chapters"][TITLES[2]].facts
    assert len(facts)==1
    assert all(part in facts[0] for part in ("R1","完全满足","P1","支持私有化部署"))
    assert "虚构" not in facts[0]

@pytest.mark.asyncio
async def test_manual_edits_are_rechecked_without_being_replaced():
    from bidmaster.agents.proposal import build_graph, Draft, TITLES
    calls = []
    async def invoke(prompt,schema):
        calls.append(schema.__name__)
        if schema.__name__=="Audit":
            return schema(issues=["待核实"])
        return schema(plan="擅自重写",requirements=["R1"],refs=["P1"])
    result = await build_graph(invoke).ainvoke(dict(**inputs(),manual=True,targets=[],
        chapters={t:Draft(plan="人工修订",requirements=["R1"],refs=["P1"]) for t in TITLES}))
    assert calls==["Audit"]*6
    assert len(result["issues"])==6
    assert all(ch.plan=="人工修订" for ch in result["chapters"].values())

@pytest.mark.asyncio
async def test_matrix_fact_citations_are_retained_even_without_draft_refs():
    from bidmaster.agents.proposal import build_graph,TITLES
    async def invoke(prompt,schema):
        if schema.__name__=="Draft":
            return schema(plan="拟采用本地方案",requirements=["R1"],refs=[])
        return schema(issues=[])
    result = await build_graph(invoke).ainvoke(inputs())
    assert result["chapters"][TITLES[2]].refs == ["P1"]


@pytest.mark.asyncio
async def test_generation_does_not_audit():
    from bidmaster.agents.proposal import build_graph,Draft
    calls=[]
    async def invoke(prompt,schema):
        calls.append(schema.__name__)
        assert schema is Draft
        return schema(plan="建议采用分阶段实施",refs=["P1"],requirements=["R1"])
    result=await build_graph(invoke,phase="generate").ainvoke(inputs())
    assert result["chapters"]
    assert "Audit" not in calls

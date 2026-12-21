import pytest
from bidmaster.documents import Document, Page


@pytest.mark.asyncio
async def test_parse_grounded():
    from bidmaster.agents.parse import build_graph
    doc = Document(filename="test.pdf",pages=[Page(number=1,text="★须提供3个案例。")])

    async def invoke(prompt, schema):
        assert "★须提供3个案例。" in prompt
        return schema.model_validate({"items":[dict(page=1, quote="★须提供3个案例。",
            category="资格要求", title="业绩", mandatory=True, conditions=[dict(
                field="case_count", op=">=", value=3)])]})

    result = await build_graph(invoke).ainvoke({"document":doc, "document_id":"p1"})
    row = result["requirements"][0]
    assert row.requirement_id == "REQ-001"
    assert row.document_id == "p1" and row.filename == "test.pdf"
    assert row.mandatory and not row.disqualifying
    assert row.conditions[0].value == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("quote,veto", [("虚构条款",""),("★须提交证书","★须提交证书"),("★须提交证书","否则投标无效")])
async def test_ungrounded(quote,veto):
    from bidmaster.agents.parse import build_graph
    doc = Document(filename="test.pdf",pages=[Page(number=1,text="★须提交证书")])
    async def invoke(prompt,schema):
        return schema(items=[dict(page=1,quote=quote,veto_quote=veto,veto_page=1,
            category="资格要求",title="资质",mandatory=True)])
    with pytest.raises(ValueError):
        await build_graph(invoke).ainvoke({"document":doc,"document_id":"d"})


@pytest.mark.asyncio
async def test_model_policy():
    from bidmaster.llm import DeepSeek
    from bidmaster.agents.parse import Batch
    from unittest.mock import AsyncMock, Mock
    from langchain_core.messages import AIMessage
    client = Mock()
    client.bind.return_value.ainvoke = AsyncMock(side_effect=[TimeoutError(),TimeoutError(),
        AIMessage(content='{"items":[]}')])
    model = DeepSeek(client, sleep=AsyncMock())
    assert (await model("问题",Batch)).items == []
    assert client.bind.return_value.ainvoke.await_count == 3
    client.bind.return_value.ainvoke = AsyncMock(side_effect=TimeoutError)
    with pytest.raises(TimeoutError):
        await model("问题",Batch)
    assert client.bind.return_value.ainvoke.await_count == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("text",["REQ-001 交付。REQ-002 须有资质，否则投标无效。","REQ-001 交付。"])
async def test_missing_or_duplicate_ids(text):
    from bidmaster.agents.parse import build_graph
    doc = Document(filename="x.pdf",pages=[Page(number=1,text=text)])
    async def invoke(prompt,schema):
        item = dict(page=1,quote="REQ-001 交付。",category="商务要求",title="交付",mandatory=True)
        return schema(items=[item] if "002" in text else [item,item])
    with pytest.raises(ValueError):
        await build_graph(invoke).ainvoke({"document":doc,"document_id":"d"})

@pytest.mark.asyncio
async def test_missing_explicit_veto_requires_review():
    from bidmaster.agents.parse import build_graph
    quote = "须提供资质，否则投标无效。"
    doc = Document(filename="test.pdf", pages=[Page(number=1, text=quote)])
    async def invoke(prompt, schema):
        return schema(items=[dict(page=1, quote=quote, category="资格要求", title="证书", mandatory=True)])
    with pytest.raises(ValueError, match="否决依据"):
        await build_graph(invoke).ainvoke({"document": doc, "document_id": "d"})

def test_deadline_from_document():
    from bidmaster.agents.parse import deadline_for
    assert deadline_for({}, ["投标截止：2027年1月2日"]) == "2027-01-02"
    with pytest.raises(ValueError):
        deadline_for({}, ["无日期"])
    with pytest.raises(ValueError):
        deadline_for({"截止日期":"2026-01-01"}, ["投标截止：2027年1月2日"])

def test_budget_persistent(tmp_path):
    from bidmaster.budget import Ledger
    path = tmp_path/"cost.db"
    ledger = Ledger(path)
    key = ledger.reserve(7_900_000)
    with pytest.raises(RuntimeError):
        Ledger(path).reserve(100_001)
    ledger.settle(key, 10)
    assert Ledger(path).total() == 10

@pytest.mark.asyncio
async def test_veto_cannot_be_cut_off_from_numbered_quote():
    from bidmaster.agents.parse import build_graph
    doc = Document(filename="v.pdf",pages=[Page(number=1,text="REQ-001 须提供证书，否则投标无效。")])
    async def invoke(prompt,schema):
        return schema(items=[dict(title="证书",page=1,quote="REQ-001 须提供证书",category="资格要求",mandatory=True)])
    with pytest.raises(ValueError,match="否决"):
        await build_graph(invoke).ainvoke({"document":doc,"document_id":"d"})


def test_procurement_dates():
    from bidmaster.agents.parse import deadline_for
    assert deadline_for({},["响应文件提交截止时间：2026年11月30日09时30分前，开标时间2026年12月1日"])=="2026-11-30"
    with pytest.raises(ValueError):
        deadline_for({},["开标时间2026年12月1日"])


@pytest.mark.asyncio
@pytest.mark.parametrize("quote,fatal",[("未取得赋码的财务报告视为无效",False),("按无效响应处理",True)])
async def test_scope(quote,fatal):
    from bidmaster.agents.parse import build_graph
    doc=Document(filename="采购.pdf",pages=[Page(number=9,text=quote)])
    async def invoke(prompt,schema):
        return schema(items=[dict(page=9,quote=quote,veto_quote=quote,title="资格",category="资格要求",mandatory=True)])
    result=await build_graph(invoke).ainvoke(dict(document=doc,document_id="d"))
    assert result["requirements"][0].disqualifying is fatal


def test_heading_numbers():
    from bidmaster.agents.parse import deadline_for
    assert deadline_for({},["响应文件提交\n4.1截止时间:2026年11月30日09时30分前"])=="2026-11-30"
    assert deadline_for({},["响应文件递交截止时间、地点 时间：2026年11月30日"])=="2026-11-30"


@pytest.mark.asyncio
async def test_unique_page_recovery():
    from bidmaster.agents.parse import build_graph
    doc=Document(filename="采购.pdf",pages=[Page(number=5,text="其他"),Page(number=6,text="须提交报告。")])
    async def invoke(prompt,schema):
        return schema(items=[dict(page=5,quote="须提交报告。",title="资格",category="资格要求",mandatory=True)])
    result=await build_graph(invoke,tolerant=True).ainvoke(dict(document=doc,document_id="d"))
    assert result["requirements"][0].page==6
    assert result["batches"][0].items[0].page==5


@pytest.mark.asyncio
async def test_bad_json_does_not_drop_later_batch():
    from bidmaster.agents.parse import build_graph
    doc=Document(filename="test.pdf",pages=[Page(number=n,text="采购要求") for n in range(1,5)])
    calls=[]
    async def invoke(prompt,schema):
        calls.append(prompt)
        if len(calls)==1:
            return schema.model_validate_json("invalid")
        return schema(items=[dict(page=4,quote="采购要求",title="说明",category="技术要求",mandatory=True)])
    result=await build_graph(invoke,tolerant=True).ainvoke(dict(document=doc,document_id="d"))
    assert len(result["requirements"])==1
    assert result["problems"][0]["batch"]==0


def test_retry_cannot_erase_existing_clause():
    from bidmaster.parse_review import resolve
    data=dict(document=dict(filename="test.pdf",pages=[dict(number=1,text="须提供证明")]),
              batches=[dict(items=[dict(page=1,quote="须提供证明",title="说明",category="技术要求",mandatory=True)])])
    with pytest.raises(ValueError,match="不能删除"):
        resolve(data,"d",dict(action="retry_batch",batch=0,correction=dict(items=[])))


def test_prompt_instruction_is_never_a_document_requirement():
    from bidmaster.agents.parse import Batch,validate_batches,PROMPT
    instruction="项目名称、预算、截止日期、采购人作为 project 字符串属性，重复页眉和说明不要当作条款。"
    doc=Document(filename="a.pdf",pages=[Page(number=1,text="采购文件封面")])
    result=validate_batches(doc,"a",[Batch(items=[dict(page=1,quote=instruction,title="说明",category="项目基本信息",mandatory=False)])],False)
    assert not result["requirements"]
    assert len(result["diagnostics"])==1


def test_explicit_cross_page_consequence_is_linked():
    from bidmaster.agents.parse import Batch,validate_batches
    doc=Document(filename="a.pdf",pages=[Page(number=1,text="须提供有效认证。"),Page(number=2,text="否则投标无效。其他内容")])
    result=validate_batches(doc,"a",[Batch(items=[dict(page=1,quote="须提供有效认证。",title="认证",category="资格要求",mandatory=True)])],False)
    req=result["requirements"][0]
    assert req.disqualifying and req.veto_page==2 and req.veto_quote=="否则投标无效。"

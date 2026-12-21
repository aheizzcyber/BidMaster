import pytest
from bidmaster.parse_review import resolve

def payload():
    return dict(document=dict(filename="采购.pdf",pages=[dict(number=1,text="必须提供证明。由此造成评审不通过的，责任自负。")]),
        batches=[dict(project={"截止日期":"2027-12-31"},items=[dict(page=1,
        quote="必须提供证明。",title="证明",mandatory=True,category="资格要求",
        veto_quote="由此造成评审不通过的，责任自负。",veto_page=1)])])

def test_continue_keeps_unresolved_requirement():
    result=resolve(payload(),"p",dict(action="continue_parse"))
    assert result["pending_risks"]
    assert len(result["requirements"])==1
    assert result["requirements"][0]["quote"]=="必须提供证明。"

def test_continue_cannot_hide_failed_batch():
    data=payload()
    data["batches"][0]={"failed":True,"items":[],"project":{"截止日期":"2027-12-31"}}
    with pytest.raises(ValueError):
        resolve(data,"p",dict(action="continue_parse"))


def test_retry_may_remove_unlocatable_output_but_keeps_valid_clause():
    data=payload()
    good=dict(page=1,quote="必须提供证明。",title="证明",mandatory=True,category="资格要求")
    bad={**good,"quote":"这是原文没有的虚构内容"}
    data["batches"]=[dict(project={"截止日期":"2027-12-31"},items=[good,bad])]
    result=resolve(data,"p",dict(action="retry_batch",batch=0,correction=dict(items=[good],project={"截止日期":"2027-12-31"})))
    assert len(result["requirements"])==1
    assert not result["problems"]


def test_explicit_pending_choice_is_persisted_and_blocks_confirmation():
    data=payload()
    item=data["batches"][0]["items"][0]
    item.update(veto_quote="",veto_page=None,review_pending=True)
    result=resolve(data,"p",{})
    assert result["batches"][0]["items"][0]["review_pending"]
    assert any(p["reason"]=="条款性质待人工确认" for p in result["problems"])
    with pytest.raises(ValueError):
        resolve(data,"p",{"action":"confirm_parse"})
    continued=resolve(data,"p",{"action":"continue_parse"})
    assert continued["pending_risks"]

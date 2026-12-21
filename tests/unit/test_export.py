from types import SimpleNamespace
from io import BytesIO
from zipfile import ZipFile

import pytest
from docx import Document
from openpyxl import load_workbook


def sample():
    from bidmaster.agents.proposal import TITLES
    return SimpleNamespace(version=6,stage="COMPLETED",payload=dict(document={"filename":"demo.pdf"},
        advice="建议投标",issues={},history=[{"reason":"核验完成","action":"approve","actor":"reviewer"}],
        chapters={k:dict(plan="建议私有化部署",refs=["E1"],requirements=["R1"]) for k in TITLES},
        requirements=[dict(requirement_id="R1",quote="企业资质",page=2,mandatory=True)],
        matches=[dict(requirement_id="R1",level="LOW",reason="有证书",status="完全满足",
                      evidence=[dict(key="E1",page=1,text="证书原文",title="证书",source="e.pdf")])]))


def test_bundle():
    from bidmaster.export import export
    name,raw=export(sample(),6,"all",True)
    assert name.endswith(".zip")
    with ZipFile(BytesIO(raw)) as z:
        assert len(z.namelist())==5
        def get(suffix):
            return BytesIO(z.read(next(n for n in z.namelist() if suffix in n)))
        assert len(Document(get("技术响应方案")).paragraphs)>6
        assert "内部" in Document(get("风险审查")).paragraphs[0].text
        assert "内部" in Document(get("决策建议")).paragraphs[0].text
        assert "核验完成" in get(".md").read().decode()
        book=load_workbook(get(".xlsx"))
        assert len(book.sheetnames)==4
        assert book["证据引用索引"]["B2"].value=="E1"


@pytest.mark.parametrize("stage,kind,formal,ver,critical",[
    ("WAITING_RISK_REVIEW","matrix",False,6,False),
    ("WAITING_FINAL_REVIEW","all",True,6,False),
    ("CANCELLED","proposal",False,6,False),
    ("COMPLETED","proposal",True,6,True),
    ("COMPLETED","risk,matrix",True,6,True),
    ("COMPLETED","all",True,5,False)])
def test_cannot_bypass(stage,kind,formal,ver,critical):
    from bidmaster.export import export
    job=sample()
    job.stage=stage
    if critical:
        job.payload["matches"][0]["level"]="CRITICAL"
    with pytest.raises(ValueError):
        export(job,ver,kind,formal)


def test_unresolved_high_risk_cannot_be_formally_exported():
    from bidmaster.export import export
    job=sample()
    job.payload["matches"][0].update(level="HIGH",status="证据不足",evidence=[])
    with pytest.raises(ValueError):
        export(job,6,"proposal",True)

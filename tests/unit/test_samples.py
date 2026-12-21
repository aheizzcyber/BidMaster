from pathlib import Path
import json
from bidmaster.documents import parse_document


def test_samples(tmp_path):
    from bidmaster.samples import generate
    generate(tmp_path)
    generate(tmp_path)
    assert {d.name:len(list(d.glob("*.pdf"))) for d in (tmp_path/"company").iterdir() if d.is_dir()} == {
        "profiles":1,"certificates":8,"cases":10,"personnel":8,"products":4,"solutions":3,"services":2
    }
    assert len(list((tmp_path / "supplementary").glob("*.pdf"))) == 2
    assert len(list((tmp_path / "tenders").glob("*.pdf"))) == 3
    for i, expected in enumerate(["建议投标","有条件投标","不建议投标"], 1):
        pdf = next((tmp_path / "tenders").glob(f"tender_{i:02}*.pdf"))
        doc = parse_document(pdf.name, pdf.read_bytes())
        answers = json.loads((tmp_path / "evaluation" / f"expected_{i:02}.json").read_text(encoding="utf8"))
        assert answers["decision"] == expected
        assert len(doc.pages) == 15
        assert len(answers["items"]) == 30
        for row in answers["items"]:
            assert row["id"] in doc.pages[row["page"]-1].text
        assert all(expected not in page.text for page in doc.pages)
        if i == 2:
            assert "采购人：某市政务服务中心" in doc.pages[0].text
        for row in answers["items"]:
            assert row["text"] in doc.pages[row["page"]-1].text.replace("\n","")

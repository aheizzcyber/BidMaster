import pymupdf
import pytest


def pdf(*texts):
    with pymupdf.open() as doc:
        for text in texts:
            page = doc.new_page()
            if text:
                page.insert_text((50, 50), text)
        return doc.tobytes()


def test_origin():
    from bidmaster.documents import parse_document
    result = parse_document("标书.PDF", pdf("ISO 9001", "120 days"))
    assert result.filename == "标书.PDF"
    assert [(p.number, p.text) for p in result.pages] == [(1, "ISO 9001"), (2, "120 days")]


@pytest.mark.parametrize("name,raw,reason", [
    ("x.doc", pdf("test"), "PDF"),
    ("x.pdf", b"", "空"),
    ("x.pdf", b"not pdf", "请上传PDF文档"),
    ("x.pdf", pdf(""), "空白"),
    ("x.pdf", pdf("A", ""), "第2页"),
])
def test_invalid(name, raw, reason):
    from bidmaster.documents import parse_document
    with pytest.raises(ValueError, match=reason):
        parse_document(name, raw)


def test_scanned():
    from bidmaster.documents import parse_document
    with pymupdf.open() as doc:
        page = doc.new_page()
        image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 10, 10), False)
        image.clear_with(200)
        page.insert_image(page.rect, pixmap=image)
        with pytest.raises(ValueError, match="扫描"):
            parse_document("scan.pdf", doc.tobytes())

def test_range_and_preflight():
    from bidmaster.uploads import select_pages, estimate
    from bidmaster.documents import Document, Page
    doc = Document(filename="采购.pdf",pages=[Page(number=i,text="招标要求") for i in range(1,10)])
    selected = select_pages(doc,"1,3-5,5",4)
    assert [p.number for p in selected.pages]==[1,3,4,5]
    assert selected.partial and estimate(selected)["batches"]==2
    for invalid in ["0","4-3","1-10","-2","1,","1-9"]:
        with pytest.raises(ValueError):
            select_pages(doc,invalid,4)


def test_history_conflict():
    from types import SimpleNamespace
    from bidmaster.uploads import conflicts
    cert=SimpleNamespace(key="cert",category="certificates",facts={"name":"CMMI","level":3})
    assert conflicts("企业持有 CMMI 五级认证",[cert])==["cert"]
    assert conflicts("CMMI三级认证",[cert])==[]

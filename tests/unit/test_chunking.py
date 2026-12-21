from bidmaster.chunking import split_document
from bidmaster.documents import Document,Page

def test_recursive_preserves_offsets_and_content():
    text="第一章 企业资料\n"+"公司具有相关经验。"*100
    chunks=split_document(Document(filename="a.pdf",pages=[Page(number=1,text=text)]))
    covered=set()
    for c in chunks:
        assert c.text==text[c.start:c.end]
        assert c.character_count==len(c.text)
        assert len(c.text)<=512
        covered.update(range(c.start,c.end))
    assert covered==set(range(len(text)))

def test_short_certificate_stays_whole():
    text="质量管理体系认证证书\n有效期2027年12月31日"
    chunks=split_document(Document(filename="cert.pdf",pages=[Page(number=3,text=text)]),"certificate")
    assert len(chunks)==1
    assert chunks[0].page==3
    assert chunks[0].strategy=="certificate"


def test_section_strategy_preserves_chapter_boundary():
    text="第一章 企业简介\n第一部分内容。\n第二章 实施方案\n第二部分内容。"
    chunks=split_document(Document(filename="a.pdf",pages=[Page(number=1,text=text)]),"section")
    assert len(chunks)==2
    assert "".join(c.text for c in chunks)==text
    assert chunks[1].text.startswith("第二章")


def test_factory_selects_by_type_and_respects_explicit_baseline():
    from bidmaster.chunking import ChunkingFactory
    assert ChunkingFactory.resolve("certificates","recursive")=="certificate"
    assert ChunkingFactory.resolve("products","recursive")=="section"
    assert ChunkingFactory.resolve("history","recursive")=="recursive"
    assert ChunkingFactory.resolve("certificates","fixed")=="fixed"

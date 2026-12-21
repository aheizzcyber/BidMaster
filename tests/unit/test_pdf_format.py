import pytest
from bidmaster.documents import parse_document

@pytest.mark.parametrize("filename,raw", [("notes.txt",b"hello"),("fake.pdf",b"hello")])
def test_pdf_required(filename: str, raw: bytes) -> None:
    with pytest.raises(ValueError, match="请上传PDF文档"):
        parse_document(filename,raw)

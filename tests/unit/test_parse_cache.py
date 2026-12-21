import pytest
from io import BytesIO
from fastapi import UploadFile,HTTPException
from bidmaster.uploads import receive
from bidmaster.documents import Document,Page

@pytest.mark.asyncio
async def test_cache_reuses_parse_but_keeps_filename(tmp_path,monkeypatch):
    calls=[]
    def parse(name,path):
        calls.append(name)
        return Document(filename=name,pages=[Page(number=1,text="证明原文")])
    monkeypatch.setattr("bidmaster.uploads.parse_document",parse)
    raw=b"%PDF-test"
    one=await receive(UploadFile(filename="one.pdf",file=BytesIO(raw)),1,cache_root=tmp_path/"a")
    two=await receive(UploadFile(filename="two.pdf",file=BytesIO(raw)),1,cache_root=tmp_path/"a")
    await receive(UploadFile(filename="other.pdf",file=BytesIO(raw)),1,cache_root=tmp_path/"b")
    assert len(calls)==2
    assert one.filename=="one.pdf" and two.filename=="two.pdf"
    with pytest.raises(HTTPException):
        await receive(UploadFile(filename="wrong.txt",file=BytesIO(raw)),1,cache_root=tmp_path/"a")

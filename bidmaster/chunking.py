"""保留原文位置的分块接口，模型不得改写证据文本。"""
from typing import Literal
from pydantic import BaseModel
from langchain_text_splitters import RecursiveCharacterTextSplitter
from bidmaster.documents import Document

class Chunk(BaseModel):
    page: int
    start: int
    end: int
    text: str
    strategy: str
    version: str = "1"
    @property
    def character_count(self) -> int:
        return len(self.text)

class RecursiveChunker:
    def split(self,text: str) -> list[tuple[int,str]]:
        splitter=RecursiveCharacterTextSplitter(
            chunk_size=512,chunk_overlap=100,keep_separator=True,
            separators=["\n\n","\n","。","；","，"," ",""],
            strip_whitespace=False,add_start_index=True)
        return [(d.metadata["start_index"],d.page_content) for d in splitter.create_documents([text])]

class CertificateChunker(RecursiveChunker):
    def split(self,text: str) -> list[tuple[int,str]]:
        return [(0,text)] if len(text)<=512 else super().split(text)

class SectionChunker(RecursiveChunker):
    def split(self,text: str) -> list[tuple[int,str]]:
        import re
        starts=sorted({0,*[m.start() for m in re.finditer(
            r"(?m)^(?:第[一二三四五六七八九十百0-9]+[章节]|[0-9]+(?:[.][0-9]+)*[、. ])",text)]})
        result=[]
        for start,end in zip(starts,[*starts[1:],len(text)]):
            if end>start:
                result.extend((start+offset,chunk) for offset,chunk in super().split(text[start:end]))
        return result

class ChunkingFactory:
    @staticmethod
    def resolve(category: str | None, configured: str) -> str:
        if configured!="recursive":
            return configured
        if category in {"certificates","personnel"}:
            return "certificate"
        if category in {"products","solutions","cases","financial"}:
            return "section"
        return "recursive"

    @staticmethod
    def create(strategy: str) -> RecursiveChunker:
        classes={"recursive":RecursiveChunker,"certificate":CertificateChunker,"section":SectionChunker}
        if strategy not in classes:
            raise ValueError("未知分块策略")
        return classes[strategy]()

def split_document(document: Document, strategy: Literal["recursive","certificate","section"]="recursive") -> list[Chunk]:
    splitter=ChunkingFactory.create(strategy)
    result=[]
    for page in document.pages:
        for start,text in splitter.split(page.text):
            if start<0 or page.text[start:start+len(text)]!=text:
                raise ValueError("分块无法回查原文")
            result.append(Chunk(page=page.number,start=start,end=start+len(text),text=text,strategy=strategy))
    return result

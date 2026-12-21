from collections.abc import Callable
from pathlib import Path

import pymupdf
from pydantic import BaseModel, Field


class Page(BaseModel):
    number: int = Field(ge=1)
    text: str


class Document(BaseModel):
    filename: str
    pages: list[Page]
    fingerprint: str = ""
    total_pages: int = 0
    partial: bool = False


def parse_pdf(filename: str, raw: bytes | Path) -> Document:
    if isinstance(raw,Path):
        with raw.open("rb") as stream:
            header = stream.read(5)
    else:
        header = raw[:5]
    if not header:
        raise ValueError("文件为空")
    if not header.startswith(b"%PDF-"):
        raise ValueError("请上传PDF文档")
    pages = []
    try:
        with (pymupdf.open(raw) if isinstance(raw,Path) else pymupdf.open(stream=raw, filetype="pdf")) as pdf:
            if pdf.needs_pass:
                raise ValueError("请上传未加密的 PDF")
            if pdf.is_repaired or not pdf.page_count:
                raise ValueError("PDF 损坏或无页面")
            for i, page in enumerate(pdf, 1):
                text = page.get_text(flags=pymupdf.TEXTFLAGS_TEXT | pymupdf.TEXT_INHIBIT_SPACES).strip()
                # 不静默丢弃缺少文本的页面，防止漏掉否决性条款。
                if not text:
                    reason = "扫描页" if page.get_image_info() else "空白页"
                    raise ValueError(f"第{i}页为{reason}，请提供可提取文字的 PDF")
                pages.append(Page(number=i, text=text))
    except (pymupdf.FileDataError, RuntimeError) as exc:
        raise ValueError("PDF 损坏，无法读取") from exc
    return Document(filename=filename, pages=pages,total_pages=len(pages))


PARSERS: dict[str, Callable[[str, bytes | Path], Document]] = {".pdf": parse_pdf}


def parse_document(filename: str, raw: bytes | Path) -> Document:
    parser = PARSERS.get(Path(filename).suffix.lower())
    if not parser:
        raise ValueError("请上传PDF文档")
    return parser(filename, raw)


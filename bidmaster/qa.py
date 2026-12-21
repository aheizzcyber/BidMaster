import json
from pydantic import BaseModel
from bidmaster.retrieval import Evidence


class Quote(BaseModel):
    key: str
    quote: str


class Selection(BaseModel):
    quotes: list[Quote]


async def answer(question: str, hits: list[Evidence], invoke) -> dict:
    sources=[]
    if hits:
        prompt = "只从证据逐字选取能直接回答问题的完整句子。保留否定限定。无关或不确定返回空数组。"
        result = await invoke(prompt+json.dumps(dict(question=question,
            hits=[h.model_dump() for h in hits]),ensure_ascii=False),Selection)
        for item in result.quotes:
            for h in hits:
                if item.key==h.key and item.quote.strip() and item.quote in h.text:
                    # 引用整段，避免抽掉限定或否定语。
                    if h.model_dump() not in sources:
                        sources.append(h.model_dump())
                    break
    return dict(answer="\n".join(s["text"] for s in sources) or "当前企业知识库中暂无充分证据",sources=sources)

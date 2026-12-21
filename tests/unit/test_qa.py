import pytest
from unittest.mock import AsyncMock
from bidmaster.retrieval import Evidence


@pytest.mark.asyncio
async def test_verified_quotes_only():
    from bidmaster.qa import answer
    ev=Evidence(key="P1",title="测试",text="支持内网部署",page=1,source="p.pdf",score=.8)
    async def ask(prompt,schema):
        return schema(quotes=[dict(key="P1",quote="支持内网部署"),dict(key="P2",quote="伪造")])
    result=await answer("可以内网部署吗", [ev], ask)
    assert result["answer"]=="支持内网部署"
    assert result["sources"][0]["key"]=="P1"
    assert "暂无充分证据" in (await answer("x",[],AsyncMock()))["answer"]

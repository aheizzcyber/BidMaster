import pytest
from pydantic import BaseModel
from bidmaster.model_router import ModelRouter

class Result(BaseModel):
    text:str

@pytest.mark.asyncio
async def test_local_mode_never_calls_cloud():
    calls=[]
    async def local(p,s): raise TimeoutError()
    async def cloud(p,s): calls.append(p);return s(text="x")
    router=ModelRouter(local,cloud,mode="local",allow_cloud=True)
    with pytest.raises(RuntimeError,match="本地"):
        await router("公开信息",Result)
    assert not calls

@pytest.mark.asyncio
async def test_private_data_never_falls_back():
    async def local(p,s):raise TimeoutError()
    async def cloud(p,s):raise AssertionError("不应外发")
    router=ModelRouter(local,cloud,mode="economy",allow_cloud=True)
    with pytest.raises(RuntimeError):
        await router("内部报价和财务明细",Result)

@pytest.mark.asyncio
async def test_redaction_and_restore():
    sent=[]
    async def local(p,s):raise TimeoutError()
    async def cloud(p,s):
        sent.append(p)
        return s(text=p)
    router=ModelRouter(local,cloud,mode="economy",allow_cloud=True)
    result=await router("联系方式13812345678",Result)
    assert "13812345678" not in sent[0]
    assert result.text=="联系方式13812345678"


@pytest.mark.asyncio
async def test_internal_policy_overrides_cloud_permission():
    from bidmaster.model_router import current_policy
    async def local(p,s):raise TimeoutError()
    async def cloud(p,s):raise AssertionError("内部资料不得外发")
    token=current_policy.set({"sensitivity":"internal"})
    try:
        with pytest.raises(RuntimeError):
            await ModelRouter(local,cloud,mode="economy",allow_cloud=True)("看似普通的企业内部描述",Result)
    finally:
        current_policy.reset(token)


@pytest.mark.asyncio
async def test_trace_reports_actual_attempts():
    from bidmaster.model_router import current_trace
    async def local(p,s):return s(text="结果")
    async def cloud(p,s):raise AssertionError()
    trace=[]
    token=current_trace.set(trace)
    try:
        await ModelRouter(local,cloud)("输入",Result)
    finally:
        current_trace.reset(token)
    assert len(trace)==1 and trace[0]["provider"]=="ollama" and trace[0]["ok"]


@pytest.mark.asyncio
async def test_complex_public_tasks_use_cloud_but_local_mode_does_not():
    from bidmaster.model_router import current_policy
    class Draft(BaseModel):
        text:str
    calls=[]
    async def local(p,s):calls.append("local");return s(text="本地")
    async def cloud(p,s):calls.append("cloud");return s(text="云端")
    token=current_policy.set({"sensitivity":"public"})
    try:
        await ModelRouter(local,cloud,mode="economy",allow_cloud=True)("公开输入",Draft)
        await ModelRouter(local,cloud,mode="local",allow_cloud=True)("公开输入",Draft)
    finally:
        current_policy.reset(token)
    assert calls==["cloud","local"]


@pytest.mark.asyncio
async def test_usage_is_from_provider_receipt():
    from bidmaster.telemetry import provider_usage
    async def local(p,s):
        provider_usage.set({"input_tokens":12,"output_tokens":4})
        return s(text="结果")
    router=ModelRouter(local,None)
    await router("输入",Result)
    assert router.metrics[-1]["input_tokens"]==12
    assert router.metrics[-1]["output_tokens"]==4
    assert router.metrics[-1]["estimated_cost_micro"]==0


def test_contact_redaction_covers_email_and_landline():
    from bidmaster.model_router import redact
    safe,mapping=redact("邮箱example@example.com，座机010-12345678，手机13812345678")
    assert "example@example.com" not in safe and "010-12345678" not in safe and "13812345678" not in safe
    assert len(mapping)==3

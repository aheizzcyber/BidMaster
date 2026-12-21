import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("live", Path(__file__).parents[1]/"evaluation/live.py")
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)


def test_no_false_success():
    with pytest.raises(ValueError):
        live.validate_pause({"stage":"FAILED","payload":{}}, [])
    rows = [{"requirement_id":f"REQ-{i:03}"} for i in range(1,31)]
    job = {"stage":"WAITING_RISK_REVIEW","payload":{"requirements":rows,"matches":rows}}
    events = [{"stage":job["stage"],"seq":1}]
    live.validate_pause(job,events)
    with pytest.raises(ValueError):
        live.validate_pause(job,[])
    with pytest.raises(ValueError):
        live.validate_pause(job,events*2)
    with pytest.raises(ValueError):
        live.validate_pause({**job,"payload":{"requirements":rows,"matches":rows[:-1]}},events)


@pytest.mark.asyncio
async def test_invalid_credentials_stop_before_upload(monkeypatch,capsys):
    async def rejected():
        return 401
    monkeypatch.setattr(live,"preflight",rejected)
    monkeypatch.setattr(live,"create_app",lambda: pytest.fail("不得创建应用"))
    assert await live.run() != 0
    assert "401" in capsys.readouterr().out

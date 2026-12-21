"""显式执行真实验收。在首次人工节点停止，未完成的场景不计为通过。"""
import asyncio
import json
import sys
from pathlib import Path
from time import perf_counter

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bidmaster.api import create_app
from bidmaster.llm import deepseek


async def preflight() -> int:
    config = dotenv_values(ROOT/"env/.env.local", interpolate=False)
    key = config.get("DEEPSEEK_API_KEY")
    if not key:
        return 401
    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
        reply = await client.get("https://api.deepseek.com/models",
                                 headers={"Authorization":f"Bearer {key}"})
        if reply.status_code == 200 and not reply.json().get("data"):
            return 503
        return reply.status_code


def validate_pause(job: dict, events: list[dict]) -> None:
    if job["stage"] not in {"WAITING_RISK_REVIEW","WAITING_FINAL_REVIEW"}:
        raise ValueError("未到达人工节点")
    seq = [event["seq"] for event in events]
    if not events or seq != sorted(set(seq)) or events[-1]["stage"] != job["stage"]:
        raise ValueError("事件流与快照不一致")
    payload = job["payload"]
    expected = {f"REQ-{i:03}" for i in range(1,31)}
    for field in ("requirements","matches"):
        rows = payload[field]
        if len(rows)!=len(expected) or {r["requirement_id"] for r in rows} != expected:
            raise ValueError("条款或匹配结果不完整")


async def exercise(client: httpx.AsyncClient, path: Path) -> None:
    model = deepseek()
    before = model.calls
    started = perf_counter()
    response = await client.post("/api/projects", files={"file":(path.name,path.read_bytes(),"application/pdf")})
    job = response.raise_for_status().json()
    route = "/api/projects/" + job["project_id"]
    print(path.name, job["project_id"], flush=True)
    stream = (await client.get(route+"/events")).raise_for_status()
    events = [json.loads(line[5:]) for line in stream.text.splitlines() if line.startswith("data:")]
    snapshot = (await client.get(route)).raise_for_status().json()
    print(snapshot["stage"], "events",len(events),"elapsed_s",round(perf_counter()-started,2),
          "calls",model.calls-before,"reserved_micro_cny",model.ledger.total(),flush=True)
    validate_pause(snapshot,events)


async def run() -> int:
    try:
        status = await preflight()
        if status != 200:
            print("模型预检失败 HTTP",status)
            return 2
        paths = sorted((ROOT/"data/tenders").glob("tender_*.pdf"))
        if len(paths)!=3:
            raise ValueError("演示文件数量异常")
        app = create_app()
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport,base_url="http://127.0.0.1") as client:
                login = await client.post("/api/login",json={"username":"engineer","demo":True})
                client.headers["Authorization"] = "Bearer "+login.raise_for_status().json()["token"]
                for path in paths:
                    await exercise(client,path)
        print("三份文件已到人工节点，仍须审核与验证导出")
        return 0
    except Exception as exc:
        print("验收中断",type(exc).__name__)
        return 1


if __name__=="__main__":
    sys.exit(asyncio.run(run(),loop_factory=asyncio.SelectorEventLoop))

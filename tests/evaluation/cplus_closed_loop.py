"""模拟资料上的真实模型闭环，自动操作仅代表测试审核，不处理真实采购审批。"""
import os,sys,asyncio,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
for k,v in {"BID_ENV":"test","BID_RUN_MODE":"economy","BID_ALLOW_CLOUD":"true",
            "HF_HUB_OFFLINE":"1","OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1"}.items():
    os.environ[k]=v
from sqlalchemy import select
from bidmaster.store import Store,Material
from fastapi.testclient import TestClient
from bidmaster.api import create_app

async def mark_simulation():
    seeds=json.loads((ROOT/"data/company/records.json").read_text(encoding="utf8"))
    ids={r["id"] for r in seeds}
    store=Store()
    await store.initialize()
    async with store.session.begin() as db:
        for m in await db.scalars(select(Material).where(Material.scope=="company",Material.tenant==store.tenant)):
            if m.key in ids:
                m.facts={**m.facts,"sensitivity":"public","simulation":True}
    await store.close()

def main():
    asyncio.run(mark_simulation())
    with TestClient(create_app(),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as client:
        def login(name):
            t=client.post("/api/login",json={"username":name,"demo":True}).json()["token"]
            client.headers["Authorization"]="Bearer "+t
        login("engineer")
        if "--resume" in sys.argv:
            key=sys.argv[sys.argv.index("--resume")+1]
            existing=client.get("/api/projects/"+key).json()
            assert existing["filename"]=="模拟验收采购文件.pdf"
            if existing["stage"] not in {"COMPLETED","CANCELLED"} and not existing["stage"].startswith("WAITING"):
                client.post("/api/projects/"+key+"/resume").raise_for_status()
        else:
            file=ROOT/"data/tenders/tender_01_normal.pdf"
            with file.open("rb") as stream:
                result=client.post("/api/projects",files={"file":("模拟验收采购文件.pdf",stream)},params={"mode":"economy","sensitivity":"public"})
            result.raise_for_status()
            key=result.json()["project_id"]
        print("project",key,flush=True)
        started=time.monotonic()
        last=None
        def wait():
            nonlocal last
            while True:
                job=client.get("/api/projects/"+key).json()
                if job["stage"]!=last:
                    print("stage",job["stage"],flush=True)
                    last=job["stage"]
                if not job["active"]:return job
                time.sleep(2)
        job=wait()
        if job["stage"]=="WAITING_RISK_REVIEW":
            login("reviewer")
            result=client.post("/api/projects/"+key+"/review",json={"action":"accept","version":job["version"],"reason":"仅模拟样本的自动验收审核，验证生成与独立审查，不代表真实采购决策"})
            result.raise_for_status()
            job=wait()
        exports={}
        if job["stage"]=="WAITING_FINAL_REVIEW" and not job["payload"].get("issues") and not job["payload"].get("pending_risks") and not any(m["level"] in {"CRITICAL","HIGH"} for m in job["payload"].get("matches",[])):
            login("reviewer")
            response=client.post("/api/projects/"+key+"/review",json={"action":"approve","version":job["version"],"reason":"模拟样本自动验收，证据与独立审查无阻断，批准测试导出"})
            response.raise_for_status()
            job=wait()
        if job["stage"] in {"COMPLETED","WAITING_FINAL_REVIEW"}:
            for kind in ("proposal","matrix","risk","log"):
                r=client.get("/api/projects/"+key+"/export",params={"version":job["version"],"formal":job["stage"]=="COMPLETED","kinds":kind})
                exports[kind]={"status":r.status_code,"bytes":len(r.content)}
        report=dict(project_id=key,stage=job["stage"],version=job["version"],seconds=round(time.monotonic()-started,2),
            requirements=len(job["payload"].get("requirements",[])),issues=job["payload"].get("issues",{}),
            problems=job["payload"].get("problems",[]),exports=exports,simulation=True)
        (ROOT/"docs/cplus-closed-loop.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        print("finished",job["stage"],len(report["issues"]),exports,flush=True)
if __name__=="__main__":
    main()

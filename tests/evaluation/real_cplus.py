"""真实双PDF进入应用，本地模型解析，停在人工节点，不代签审核。"""
import os,sys,time,json,asyncio,sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
os.environ["BID_ENV"]="test"
os.environ["BID_RUN_MODE"]="economy" if "--economy" in sys.argv else "local"
os.environ["BID_ALLOW_CLOUD"]="true" if "--economy" in sys.argv else "false"
os.environ["HF_HUB_OFFLINE"]="1"
os.environ["OMP_NUM_THREADS"]="1"
os.environ["OPENBLAS_NUM_THREADS"]="1"
from fastapi.testclient import TestClient
from bidmaster.api import create_app

def main():
    files=sorted((ROOT.parent/"招标文件").glob("*.pdf"),key=lambda p:p.stat().st_size)
    assert len(files)==2
    with TestClient(create_app(),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as client:
        token=client.post("/api/login",json={"username":"engineer","demo":True}).json()["token"]
        client.headers["Authorization"]="Bearer "+token
        with files[0].open("rb") as tender,files[1].open("rb") as material:
            response=client.post("/api/projects",files={"file":(files[0].name,tender),"material":(files[1].name,material)},params={"sensitivity":"public" if "--economy" in sys.argv else "internal"})
        response.raise_for_status()
        key=response.json()["project_id"]
        print("created",key,flush=True)
        before=time.monotonic()
        last=None
        while True:
            job=client.get("/api/projects/"+key).json()
            if job["stage"]!=last:
                print("stage",job["stage"],flush=True)
                last=job["stage"]
            if not job["active"]:
                p=job["payload"]
                result=dict(project_id=key,stage=job["stage"],pages=len(p["document"]["pages"]),
                    requirements=len(p.get("requirements",[])),problems=len(p.get("problems",[])),
                    seconds=round(time.monotonic()-before,2),mode=os.environ["BID_RUN_MODE"],error=p.get("error"))
                Path("docs/real-cplus-economy-result.json" if "--economy" in sys.argv else "docs/real-cplus-result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
                print(result,flush=True)
                break
            time.sleep(2)

if __name__=="__main__":
    main()

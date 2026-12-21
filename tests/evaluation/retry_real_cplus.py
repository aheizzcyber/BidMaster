"""只恢复真实测试项目的失败批次，保留人工业务判断。"""
import os,sys,asyncio,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
os.environ["BID_ENV"]="test"
os.environ["BID_RUN_MODE"]="economy"
os.environ["BID_ALLOW_CLOUD"]="true"
os.environ["HF_HUB_OFFLINE"]="1"
os.environ["OMP_NUM_THREADS"]="1"
os.environ["OPENBLAS_NUM_THREADS"]="1"
from bidmaster.store import Store
from bidmaster.workflow import Workflow
from bidmaster.llm import model_factory

async def main():
    store=Store()
    try:
        async with Workflow(store,model_factory(),source="deepseek") as workflow:
            key="1c84e15fd8684929a4968cf7517806b4"
            job=await workflow.get(key)
            indices=sorted({p["batch"] for p in job.payload["problems"]
                 if p["reason"] not in {"否决依据范围不明确","缺少否决依据"} and "batch" in p})
            print("retry_batches",indices,flush=True)
            for index in indices:
                job=await workflow.get(key)
                job=await workflow.run(key,{"action":"retry_batch","batch":index,"version":job.version,
                    "reason":"恢复格式异常或无法定位的解析批次，不替代人工否决性质判断"},"engineer")
                print("batch_done",index,job.version,len(job.payload["problems"]),flush=True)
            result=dict(project_id=key,stage=job.stage,version=job.version,
                requirements=len(job.payload["requirements"]),problems=[
                    {k:v for k,v in p.items() if k in {"page","batch","reason"}} for p in job.payload["problems"]])
            (ROOT/"docs/real-cplus-retry-result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    finally:
        await store.close()
if __name__=="__main__":
    asyncio.run(main(),loop_factory=asyncio.SelectorEventLoop)

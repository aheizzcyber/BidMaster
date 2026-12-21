import asyncio
import os
import json
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from bidmaster.store import ORG, Store
from bidmaster.retrieval import RetrievalService


async def measure():
    store = Store()
    service = RetrievalService(store)
    cache = {}
    rows = []
    try:
        await store.initialize()
        await service.index(ORG)
        for path in sorted(Path("data/evaluation").glob("expected_*.json")):
            for item in json.loads(path.read_text(encoding="utf8"))["items"]:
                gold = set(item["evidence"])
                if not gold:
                    continue
                query = item["text"]
                if query not in cache:
                    pool = []
                    hits = await service.search(ORG,"company",query,trace=pool)
                    cache[query] = (pool,[e.key for e in hits])
                pool,hits = cache[query]
                rows.append(dict(scenario=path.stem,id=item["id"],gold=sorted(gold),pool=pool,hits=hits,
                    recall10=len(gold.intersection(pool))/len(gold),recall3=len(gold.intersection(hits))/len(gold)))
        print(len(rows),len(cache),mean(r["recall10"] for r in rows),mean(r["recall3"] for r in rows))
        Path(os.getenv("BID_EVAL_REPORT","docs/retrieval-results.json")).write_text(json.dumps(rows,indent=2),encoding="utf8")
    finally:
        await store.close()


if __name__=="__main__":
    asyncio.run(measure())

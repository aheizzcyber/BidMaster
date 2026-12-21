"""只读评测真实项目首轮匹配快照，禁止在业务代码导入。"""
import asyncio
import json
import sys
from pathlib import Path
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from bidmaster.store import Store, ORG
from bidmaster.workflow import Job, Snapshot
from bidmaster.samples import PROJECTS


def compact(value: str) -> str:
    return "".join(value.split())


async def report(ids: list[str]) -> None:
    store = Store()
    try:
        async with store.session() as db:
            for key in ids:
                job = await db.get(Job,key)
                if not job or job.payload.get("source") != "deepseek":
                    raise ValueError("必须指定真实项目")
                snapshots = list(await db.scalars(select(Snapshot).where(Snapshot.job_id==key).order_by(Snapshot.version)))
                data = next((s.payload for s in snapshots if s.payload.get("matches")),None)
                if not data:
                    print(key,"未完成匹配")
                    continue
                n = int(data["document"]["filename"].split("_")[1])
                slug,title,budget = PROJECTS[n-1]
                if data["document"]["filename"] != f"tender_{n:02}_{slug}.pdf":
                    raise ValueError("不是演示文件")
                gold = json.loads((ROOT/f"data/evaluation/expected_{n:02}.json").read_text(encoding="utf8"))
                materials = {m.key:m for m in await store.materials(ORG,key)}
                reqs = {r["requirement_id"]:r for r in data["requirements"]}
                matches = {m["requirement_id"]:m for m in data["matches"]}
                project = data["project"]
                fields = [title, str(budget)+"万元",title[:2]+"政务服务中心","2026年12月31日"]
                values = [compact(v) for v in project.values()]
                scores = {"project_fields":sum(v in values for v in fields)}
                rows = []
                for g in gold["items"]:
                    rid = g["id"]
                    r = reqs.get(rid,{})
                    m = matches.get(rid,{})
                    hits = m.get("evidence",[])
                    invalid = []
                    for h in hits:
                        doc = materials.get(h["key"])
                        pages = doc.content.split("\f") if doc else []
                        if not (doc and h["source"]==doc.path and 0<h["page"]<=len(pages)
                                and h["text"] and h["text"] in pages[h["page"]-1]):
                            invalid.append(h["key"])
                    rows.append(dict(id=rid,found=bool(r),quote=r.get("page")==g["page"] and
                        compact(g["text"]) in compact(r.get("quote","")),mandatory=r.get("mandatory"),
                        required=g["mandatory"],veto=r.get("disqualifying"),expected_veto=g["veto"],
                        status=m.get("status"),expected=g["status"],level=m.get("level"),risk=g["risk"],
                        evidence=[h["key"] for h in hits],gold=g["evidence"],invalid=invalid))
                scores.update(found=sum(r["found"] for r in rows),quotes=sum(r["quote"] for r in rows),
                    status=sum(r["status"]==r["expected"] for r in rows),
                    risks=sum(r["level"]==r["risk"] for r in rows),
                    missing_mandatory=sum(r["required"] and not r["mandatory"] for r in rows),
                    extra_mandatory=sum(not r["required"] and bool(r["mandatory"]) for r in rows),
                    missing_veto=sum(r["expected_veto"] and not r["veto"] for r in rows),
                    invalid=sum(len(r["invalid"]) for r in rows),advice=data["advice"],expected=gold["decision"])
                print(n,scores)
                (ROOT/f"docs/live-{key}.json").write_text(json.dumps(dict(scores=scores,rows=rows),
                    indent=2,ensure_ascii=False),encoding="utf8")
    finally:
        await store.close()


if __name__=="__main__":
    asyncio.run(report(sys.argv[1:]))

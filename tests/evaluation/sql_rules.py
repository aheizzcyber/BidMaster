"""评测专用，业务判断完成后才读取标注结果。"""
import asyncio
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bidmaster.agents.match import structured
from bidmaster.agents.parse import Requirement, deadline_for
from bidmaster.documents import parse_document
from bidmaster.store import Store, ORG


async def evaluate() -> None:
    db = Store()
    rows = []
    try:
        docs = [d for d in await db.materials(ORG) if d.verified and d.scope=="company"]
        for path in sorted(Path("data/tenders").glob("tender_*.pdf")):
            doc = parse_document(path.name,path.read_bytes())
            at = date.fromisoformat(deadline_for({},[p.text for p in doc.pages]))
            actual = {}
            for page in doc.pages:
                for key, quote in re.findall(r"(REQ-\d+)\s*([^。]+。)",page.text):
                    req = Requirement(requirement_id=key,quote=quote,page=page.number,filename=path.name,
                        document_id=path.stem,mandatory=False,disqualifying=False,category="技术要求",title=key)
                    result = structured(req,docs,at)
                    if result:
                        status, evidence, _ = result
                        actual[key] = (status.value,sorted({e.key for e in evidence}))
            gold = json.loads(Path("data/evaluation/expected_"+path.stem.split("_")[1]+".json").read_text(encoding="utf8"))
            for item in gold["items"]:
                if item["id"] in actual:
                    status, keys = actual[item["id"]]
                    rows.append(dict(file=path.name,id=item["id"],status=status,keys=keys,
                        expected=item["status"],evidence=sorted(item["evidence"])))
        print(len(rows),sum(r["status"]==r["expected"] for r in rows),sum(r["keys"]==r["evidence"] for r in rows))
        Path("docs/sql-results.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(evaluate())

import asyncio
from pathlib import Path
from fastapi.testclient import TestClient

def test_ai_classification_stays_unverified_and_protects_history():
    from bidmaster.api import create_app
    from test_workflow import fake_model
    async def invoke(prompt,schema):
        if schema.__name__=="Classification":
            return schema(category="certificates",reason="模拟本地建议")
        return await fake_model(prompt,schema)
    with TestClient(create_app(invoke),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as client:
        token=client.post("/api/login",json={"username":"admin","demo":True}).json()["token"]
        client.headers["Authorization"]="Bearer "+token
        raw=Path("frontend/tests/sample.pdf").read_bytes()
        item=client.post("/api/materials",files={"file":("待分类资料.pdf",raw)}).json()
        response=client.post("/api/materials/"+item["key"]+"/classify")
        assert response.status_code==200
        found=next(m for m in client.get("/api/materials").json() if m["key"]==item["key"])
        assert found["category"]=="certificates" and not found["verified"]
        history=client.post("/api/materials",files={"file":("历史响应文件.pdf",raw)}).json()
        assert client.post("/api/materials/"+history["key"]+"/classify").status_code==409

import asyncio
from pathlib import Path
from fastapi.testclient import TestClient

def test_dual_upload_project_scope():
    from bidmaster.api import create_app
    from test_workflow import fake_model
    raw=Path("frontend/tests/sample.pdf").read_bytes()
    with TestClient(create_app(fake_model),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as client:
        token=client.post("/api/login",json={"username":"engineer","demo":True}).json()["token"]
        client.headers["Authorization"]="Bearer "+token
        result=client.post("/api/projects",files={
            "file":("采购要求.pdf",raw),"material":("历史响应文件.pdf",raw)})
        assert result.status_code==202
        key=result.json()["project_id"]
        tender=client.get("/api/projects/"+key+"/file")
        assert tender.status_code==200 and tender.content==raw
        materials=client.get("/api/materials",params={"scope":key}).json()
        added=[m for m in materials if m["title"]=="历史响应文件.pdf" and m["scope"]==key]
        assert len(added)==1
        assert added[0]["category"]=="history"
        original=client.get("/api/materials/"+added[0]["key"]+"/file",params={"scope":key})
        assert original.status_code==200
        assert original.content==raw
        assert not any(m["key"]==added[0]["key"] for m in client.get("/api/materials").json())

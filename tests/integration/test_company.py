import asyncio
from fastapi.testclient import TestClient

def test_company_configuration_permissions():
    from bidmaster.api import create_app
    from test_workflow import fake_model
    with TestClient(create_app(fake_model),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as client:
        def login(name):
            token=client.post("/api/login",json={"username":name,"demo":True}).json()["token"]
            client.headers["Authorization"]="Bearer "+token
        login("engineer")
        assert client.get("/api/company").status_code==200
        assert client.put("/api/company",json={"name":"测试企业"}).status_code==403
        login("admin")
        before=client.get("/api/company").json()
        try:
            assert client.put("/api/company",json={"name":"测试企业","introduction":"自述拥有某证书"}).status_code==200
            assert client.get("/api/company").json()["name"]=="测试企业"
        finally:
            client.put("/api/company",json=before)


def test_custom_company_isolation(monkeypatch):
    from bidmaster.api import create_app
    from test_workflow import fake_model
    monkeypatch.setenv("BID_COMPANY_ID","company-contract-test")
    with TestClient(create_app(fake_model),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as client:
        token=client.post("/api/login",json={"username":"admin","demo":True}).json()["token"]
        client.headers["Authorization"]="Bearer "+token
        assert client.put("/api/company",json={"name":"虚拟通用企业"}).status_code==200
        assert client.get("/api/company").json()["name"]=="虚拟通用企业"
        jobs=client.get("/api/projects").json()
        assert not any(j["project_id"]=="1c84e15fd8684929a4968cf7517806b4" for j in jobs)
        assert client.get("/api/projects/1c84e15fd8684929a4968cf7517806b4").status_code==404

import asyncio
from fastapi.testclient import TestClient
from jose import jwt

def test_token_bound_to_environment():
    from bidmaster.api import create_app
    from test_workflow import fake_model
    with TestClient(create_app(fake_model),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as client:
        token=client.post("/api/login",json={"username":"engineer","demo":True}).json()["token"]
        from bidmaster.store import Store
        secret=Store().cfg["JWT_SECRET_KEY"]
        payload=jwt.decode(token,secret,algorithms=["HS256"],audience="bidmaster")
        assert payload["environment"]=="test"
        payload["environment"]="demo"
        other=jwt.encode(payload,secret,algorithm="HS256")
        assert client.get("/api/me",headers={"Authorization":"Bearer "+other}).status_code==401

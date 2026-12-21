from fastapi.testclient import TestClient


def test_auth():
    from bidmaster.api import create_app
    with TestClient(create_app(),backend_options={"loop_factory":__import__("asyncio").SelectorEventLoop}) as client:
        assert client.get("/api/me").status_code==401
        for user in ("engineer","reviewer","admin"):
            resp=client.post("/api/login",json={"username":user,"demo":True})
            assert resp.status_code==200
            assert "password" not in resp.text
            headers={"Authorization":"Bearer "+resp.json()["token"]}
            assert client.get("/api/me",headers=headers).json()["role"]==user
            assert client.get("/api/admin/users",headers=headers).status_code==(200 if user=="admin" else 403)
        assert client.post("/api/login",json={"username":"admin","password":"wrong"}).status_code==401
        assert client.get("/api/me",headers={"Authorization":"Bearer invalid"}).status_code==401


def test_upload_and_review():
    from bidmaster.api import create_app
    from test_workflow import fake_model
    import pymupdf, asyncio, time, json
    with TestClient(create_app(fake_model),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as client:
        def login(user):
            resp=client.post("/api/login",json={"username":user,"demo":True})
            return {"Authorization":"Bearer "+resp.json()["token"]}
        eng,rev=login("engineer"),login("reviewer")
        assert client.post("/api/projects",headers=eng,files={"file":("x.pdf",b"")}).status_code==422
        with pymupdf.open() as doc:
            doc.new_page().insert_text((40,50),"须具备CMMI五级认证，否则投标无效。须具备有效的ISO 9001认证。",fontname="china-s")
            upload = {"file":("test.pdf",doc.tobytes())}
        assert client.post("/api/projects",headers=rev,files=upload).status_code==403
        resp = client.post("/api/projects",headers=eng,files=upload)
        assert resp.status_code==202
        path="/api/projects/"+resp.json()["project_id"]
        def wait(stage):
            for _ in range(100):
                obj=client.get(path,headers=eng).json()
                if obj["stage"]==stage:
                    return obj
                time.sleep(.1)
            raise AssertionError(obj["stage"])
        obj = wait("WAITING_RISK_REVIEW")
        event_text=client.get(path+"/events?after=1",headers=eng).text
        events=[json.loads(l[5:]) for l in event_text.splitlines() if l.startswith("data:")]
        assert events and all(e["seq"]>1 for e in events)
        assert events[-1]["stage"]==obj["stage"]
        decision=dict(action="accept",version=obj["version"],reason="内部参考")
        assert client.post(path+"/review",headers=eng,json=decision).status_code==403
        for _ in range(2):
            assert client.post(path+"/review",headers=rev,json=decision).is_success
        assert len(wait("WAITING_FINAL_REVIEW")["payload"]["history"])==1
        events = client.get(path+"/events",headers=eng).text
        assert "REQ-002" in events
        assert "总体技术方案" in events
        version=wait("WAITING_FINAL_REVIEW")["version"]
        url=path+f"/export?version={version}&kinds=all"
        assert client.get(url+"&formal=true",headers=eng).status_code==409
        assert client.get(url+"&formal=false",headers=eng).content.startswith(b"PK")


def test_supplement():
    from bidmaster.api import create_app
    from test_workflow import fake_model
    import asyncio
    from pathlib import Path
    with TestClient(create_app(fake_model),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as c:
        def headers(name):
            t=c.post("/api/login",json={"username":name,"demo":True}).json()["token"]
            return {"Authorization":"Bearer "+t}
        user,reviewer=headers("engineer"),headers("reviewer")
        raw=Path("data/supplementary/service_proof.pdf").read_bytes()
        job=c.post("/api/projects",headers=user,files={"file":("test.pdf",raw)}).json()["project_id"]
        url="/api/materials?scope="+job
        r=c.post(url,headers=user,files={"file":("proof.pdf",raw)})
        assert r.status_code==201
        item=r.json()
        assert not item["verified"] and not item["indexed"]
        route="/api/materials/"+item["key"]+"/confirm?scope="+job
        assert c.post(route,headers=user).status_code==403
        assert c.post(route,headers=reviewer).status_code==200
        records=c.get(url,headers=user).json()
        assert any(m["key"]==item["key"] and m["verified"] and m["indexed"] for m in records)
        assert not any(m["key"]==item["key"] for m in c.get("/api/materials",headers=user).json())

def test_real_dashboard_excludes_fixture_jobs():
    import asyncio
    from bidmaster.api import create_app
    with TestClient(create_app(),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as c:
        token = c.post("/api/login",json=dict(username="engineer",demo=True)).json()["token"]
        jobs = c.get("/api/projects",headers={"Authorization":"Bearer "+token}).json()
        assert all(j.get("source") == "deepseek" for j in jobs)

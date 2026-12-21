import asyncio,time
from pathlib import Path
from fastapi.testclient import TestClient

def test_invalid_review_preserves_human_pause_and_can_retry():
    from bidmaster.api import create_app
    from test_workflow import fake_model
    with TestClient(create_app(fake_model),backend_options={"loop_factory":asyncio.SelectorEventLoop}) as client:
        def login(name):
            token=client.post("/api/login",json={"username":name,"demo":True}).json()["token"]
            client.headers["Authorization"]="Bearer "+token
        def wait(key):
            for _ in range(300):
                job=client.get("/api/projects/"+key).json()
                if not job["active"]:return job
                time.sleep(0.05)
            raise AssertionError("任务未结束")
        login("engineer")
        raw=Path("frontend/tests/sample.pdf").read_bytes()
        key=client.post("/api/projects",files={"file":("review-recovery.pdf",raw)}).json()["project_id"]
        job=wait(key)
        assert job["stage"]=="WAITING_RISK_REVIEW"
        login("reviewer")
        response=client.post("/api/projects/"+key+"/review",json={"action":"set_weights","version":job["version"],"reason":"测试无效权重的可恢复性","weights":[]})
        assert response.status_code==202
        failed=wait(key)
        assert failed["stage"]=="WAITING_RISK_REVIEW"
        assert "权重" in failed["payload"]["error"]
        assert client.post("/api/projects/"+key+"/review",json={"action":"accept","version":failed["version"],"reason":"模拟审核，仅继续内部分析"}).status_code==202
        finished=wait(key)
        assert finished["stage"]=="WAITING_FINAL_REVIEW"
        assert "error" not in finished["payload"]

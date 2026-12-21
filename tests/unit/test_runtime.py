import pytest
from bidmaster.runtime import Runtime

def test_environment_isolation():
    demo,test,prod=(Runtime(environment=e) for e in ("demo","test","production"))
    assert len({r.database for r in (demo,test,prod)})==3
    assert len({r.collection for r in (demo,test,prod)})==3
    assert len({r.storage for r in (demo,test,prod)})==3
    assert not prod.seed_demo
    assert test.seed_demo

def test_invalid_environment():
    with pytest.raises(ValueError):
        Runtime(environment="../demo")


def test_store_uses_environment(monkeypatch):
    from bidmaster.store import Store
    monkeypatch.setenv("BID_ENV","test")
    store=Store()
    assert store.cfg["DB_NAME"]=="bidmaster_test"
    assert store.engine.url.database=="bidmaster_test"
    assert store.data_root==store.runtime.storage

def test_production_never_seeds(monkeypatch):
    from bidmaster.store import Store
    monkeypatch.setenv("BID_ENV","production")
    store=Store()
    assert not store.runtime.seed_demo
    assert store.engine.url.database=="bidmaster_production"


def test_custom_company_identifier(monkeypatch):
    from bidmaster.store import Store
    monkeypatch.setenv("BID_COMPANY_ID","acme")
    assert Store().tenant=="acme"
    monkeypatch.setenv("BID_COMPANY_ID",'bad" or true')
    with pytest.raises(ValueError):
        Store()

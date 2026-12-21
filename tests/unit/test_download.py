import hashlib
from types import SimpleNamespace
from unittest.mock import MagicMock

import requests
import pytest
from scripts_models import obtain


def test_resume(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    target = tmp_path/"models/embedding/bge-m3/config.json"
    target.parent.mkdir(parents=True)
    temp = target.with_suffix(".json.part")
    temp.write_bytes(b"ab")
    meta = {"Name":target.name,"Size":4,"Sha256":hashlib.sha256(b"abcd").hexdigest()}
    seen = []
    def get(url, **opts):
        if "/files?" in url:
            return SimpleNamespace(json=lambda: {"Data":{"Files":[meta]}})
        response = MagicMock()
        response.__enter__.return_value = response
        response.status_code = 206
        seen.append(opts["headers"]["Range"])
        response.headers = {"Content-Range":"bytes 2-3/4" if len(seen)>1 else "bytes 0-1/4"}
        response.iter_content.return_value = [b"cd" if len(seen)>1 else b"ab"]
        return response
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr("time.sleep",lambda seconds: None)
    obtain("bge-m3")
    assert target.read_bytes() == b"abcd"
    assert seen == ["bytes=2-","bytes=2-"]

"""环境名称统一校验，数据库、向量集合和文件目录同时隔离。"""
from pathlib import Path
from typing import Literal
from pydantic import BaseModel

class Runtime(BaseModel):
    environment: Literal["demo", "test", "production"] = "demo"

    @property
    def database(self) -> str:
        return "bidmaster_" + self.environment

    @property
    def collection(self) -> str:
        return "bidmaster_" + self.environment + "_evidence_v2"

    @property
    def storage(self) -> Path:
        return Path(__file__).resolve().parents[1] / "data" / "environments" / self.environment

    @property
    def seed_demo(self) -> bool:
        return self.environment in {"demo", "test"}


from functools import lru_cache
import os
from dotenv import dotenv_values

@lru_cache(maxsize=1)
def local_settings() -> dict:
    return dict(dotenv_values(Path(__file__).resolve().parents[1]/"env/.env.local",interpolate=False))

def setting(name: str, default: str) -> str:
    return os.getenv(name) or local_settings().get(name) or default

import asyncio
import hashlib
import hmac
import json
import os
import re
from bidmaster.runtime import Runtime
from pathlib import Path

import bcrypt
from dotenv import dotenv_values
from sqlalchemy import URL, select, text
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

ROOT = Path(__file__).resolve().parents[1]
ORG = "xinglan"


class Base(DeclarativeBase):
    __abstract__ = True
    __table_args__ = {"schema": "bidmaster"}


class User(Base):
    __tablename__ = "users"
    tenant: Mapped[str] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    role: Mapped[str]
    password_hash: Mapped[str]


class Material(Base):
    __tablename__ = "materials"
    tenant: Mapped[str] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(primary_key=True)
    category: Mapped[str]
    title: Mapped[str]
    content: Mapped[str]
    path: Mapped[str]
    facts: Mapped[dict] = mapped_column(JSONB)
    verified: Mapped[bool]
    indexed: Mapped[bool] = mapped_column(default=False)


class Store:
    def __init__(self) -> None:
        self.cfg = cfg = dict(dotenv_values(ROOT / "env/.env.local", interpolate=False))
        self.runtime = Runtime(environment=os.getenv("BID_ENV", cfg.get("BID_ENV", "demo")))
        self.tenant=os.getenv("BID_COMPANY_ID",cfg.get("BID_COMPANY_ID","xinglan" if self.runtime.seed_demo else "company"))
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}",self.tenant):
            raise ValueError("企业标识只能包含字母、数字、下划线和短横线")
        # 演示库沿用现有数据库以保留历史数据。
        if self.runtime.environment != "demo":
            cfg["DB_NAME"] = self.runtime.database
        self.data_root = ROOT / "data" if self.runtime.environment == "demo" else self.runtime.storage
        if cfg["DB_HOST"] not in {"localhost","127.0.0.1"} or cfg["DB_PORT"] != "5434":
            raise RuntimeError("只允许连接本地 multi-agent-edu 测试实例")
        url = URL.create("postgresql+asyncpg", username=cfg["DB_USER"], password=cfg["DB_PASSWORD"],
                         host="127.0.0.1", port=5434, database=cfg["DB_NAME"])
        self.engine = create_async_engine(url, pool_pre_ping=True, hide_parameters=True)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)

    def demo_password(self, username: str) -> bytes:
        # 仅本机演示使用，不将默认口令写入样例和日志。
        return hmac.digest(self.cfg["JWT_SECRET_KEY"].encode(), ("demo/"+username).encode(),
                           hashlib.sha256).hex().encode()

    async def initialize(self) -> None:
        records = json.loads((ROOT/"data/company/records.json").read_text(encoding="utf8"))
        async with self.engine.begin() as conn:
            await conn.execute(text("CREATE SCHEMA IF NOT EXISTS bidmaster"))
            await conn.run_sync(Base.metadata.create_all)
        if not self.runtime.seed_demo:
            return
        async with self.session.begin() as db:
            for role, name in [("engineer","张明"),("reviewer","李华"),("admin","王伟")]:
                if await db.get(User,(self.tenant,role)):
                    continue
                hashed = await asyncio.to_thread(bcrypt.hashpw,self.demo_password(role),bcrypt.gensalt())
                await db.execute(insert(User).values(tenant=self.tenant, username=role, role=role, name=name,
                                 password_hash=hashed.decode()).on_conflict_do_nothing())
            rows = [dict(tenant=self.tenant,key=r["id"],scope="company",category=r["group"],
                         title=r["title"],content=r["content"],path="company/"+r["path"],
                         facts={**r["facts"],"simulation":True,"sensitivity":"public"},verified=True) for r in records]
            await db.execute(insert(Material).values(rows).on_conflict_do_nothing())
            # 仅对与随工程提供的虚拟资料完全一致的记录补充演示标记。
            for record in records:
                material=await db.get(Material,(self.tenant,record["id"],"company"))
                if material and material.content==record["content"] and material.path=="company/"+record["path"]:
                    material.facts={**material.facts,"simulation":True,"sensitivity":"public"}

    async def materials(self, tenant: str, scope: str = "company") -> list[Material]:
        async with self.session() as db:
            query = select(Material).where(Material.tenant==tenant,Material.scope.in_(["company",scope]),
                                           Material.category!="history",Material.verified.is_(True)).order_by(Material.key)
            return list(await db.scalars(query))

    async def users(self, tenant: str) -> list[User]:
        async with self.session() as db:
            return list(await db.scalars(select(User).where(User.tenant==tenant)))

    async def close(self) -> None:
        await self.engine.dispose()

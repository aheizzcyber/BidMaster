from pathlib import Path
import asyncio
import asyncpg
from dotenv import dotenv_values
from pymilvus import connections, utility

cfg = dotenv_values(Path(__file__).resolve().parents[2] / "env/.env.local")


async def check_postgres():
    db = await asyncpg.connect(host=cfg["DB_HOST"], port=int(cfg["DB_PORT"]),
                               user=cfg["DB_USER"], password=cfg["DB_PASSWORD"],
                               database=cfg["DB_NAME"], timeout=10)
    try:
        assert await db.fetchval("SELECT to_regnamespace('eduagent') IS NOT NULL")
        await db.execute("CREATE TEMP TABLE connection_check (id integer)")
        await db.execute("INSERT INTO connection_check VALUES (1)")
        assert await db.fetchval("SELECT id FROM connection_check") == 1
    finally:
        await db.close()


def test_postgres():
    asyncio.run(check_postgres())


def test_milvus():
    alias = "eduagent_check"
    connections.connect(alias, host=cfg["MILVUS_HOST"], port=cfg["MILVUS_PORT"], timeout=10)
    try:
        assert isinstance(utility.list_collections(using=alias, timeout=10), list)
    finally:
        connections.disconnect(alias)

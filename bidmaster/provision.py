"""只创建独立数据库，禁止覆盖或删除已有库。"""
from dotenv import dotenv_values
from psycopg import connect, sql
from bidmaster.runtime import Runtime
from bidmaster.store import ROOT

def provision() -> None:
    cfg = dotenv_values(ROOT / "env/.env.local", interpolate=False)
    if cfg["DB_HOST"] not in {"localhost", "127.0.0.1"} or cfg["DB_PORT"] != "5434":
        raise RuntimeError("仅允许当前 multi-agent-edu 实例")
    with connect(host="127.0.0.1", port=5434, dbname=cfg["DB_NAME"],
                 user=cfg["DB_USER"], password=cfg["DB_PASSWORD"], autocommit=True) as conn:
        for environment in ("test", "production"):
            name = Runtime(environment=environment).database
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s",(name,)).fetchone():
                conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            print(environment + " 数据库已就绪")

if __name__ == "__main__":
    provision()

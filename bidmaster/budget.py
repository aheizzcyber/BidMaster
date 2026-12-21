"""单位为百万分之一元。异常、断电或没有用量回执时不释放预留。"""
import sqlite3
from contextlib import closing
from pathlib import Path


CAP = 8_000_000


class Ledger:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS charges (amount INTEGER NOT NULL)")

    def reserve(self, amount: int) -> int:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if amount <= 0 or self.total() + amount > CAP:
                raise RuntimeError("DeepSeek 预算不足")
            return db.execute("INSERT INTO charges VALUES (?)", (amount,)).lastrowid

    def settle(self, key: int, amount: int) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE charges SET amount=? WHERE rowid=?", (amount, key))

    def total(self) -> int:
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT COALESCE(SUM(amount),0) FROM charges").fetchone()[0]

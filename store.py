"""One serializable write per case. Whole-case locking keeps the small demo inspectable."""
import base64
import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get("QUAY_DATA", "runtime"))
DSN = os.getenv("DATABASE_URL", "")
PG = bool(DSN)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def connect():
    if PG:
        import psycopg
        return psycopg.connect(DSN)
    ROOT.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(ROOT/"desk.sqlite", timeout=30, isolation_level=None)


def sql(db, query, args=()):
    return db.execute(query.replace("?", "%s") if PG else query, args)


@contextmanager
def tx(write=False):
    db = connect()
    try:
        if not PG:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def setup():
    with tx(True) as db:
        for stmt in (
            "CREATE TABLE IF NOT EXISTS cases (tenant TEXT, id TEXT, body TEXT NOT NULL, PRIMARY KEY(tenant,id))",
            "CREATE TABLE IF NOT EXISTS originals (tenant TEXT, hash TEXT, bytes TEXT NOT NULL, PRIMARY KEY(tenant,hash))",
            "CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, actor TEXT NOT NULL, expires BIGINT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS effects (tenant TEXT, id TEXT, caseid TEXT, kind TEXT, payload TEXT, status TEXT, PRIMARY KEY(tenant,id))",
            "CREATE TABLE IF NOT EXISTS mailbox (tenant TEXT, id TEXT, payload TEXT, PRIMARY KEY(tenant,id))",
            "CREATE TABLE IF NOT EXISTS inbound (tenant TEXT,sha TEXT,status TEXT,PRIMARY KEY(tenant,sha))",
            "CREATE TABLE IF NOT EXISTS inbox (tenant TEXT,mid TEXT,sha TEXT NOT NULL,subject TEXT,version INTEGER,received TEXT,target TEXT,reason TEXT,actor TEXT,PRIMARY KEY(tenant,mid))",
        ):
            sql(db, stmt)


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def get(db, tenant, cid, lock=False):
    cur = sql(db, "SELECT body FROM cases WHERE tenant=? AND id=?" + (" FOR UPDATE" if PG and lock else ""), (tenant,cid)).fetchone()
    if not cur:
        raise Problem(404, "Case unavailable")
    return json.loads(cur[0])


def save(db, case):
    sql(db, "UPDATE cases SET body=? WHERE tenant=? AND id=?", (json.dumps(case), case["tenant"], case["id"]))


def retain(db, tenant, data):
    sha = digest(data)
    sql(db,"INSERT INTO originals VALUES(?,?,?) ON CONFLICT DO NOTHING",(tenant,sha,base64.b64encode(data).decode()))
    return sha


def original(db, tenant, sha):
    row = sql(db,"SELECT bytes FROM originals WHERE tenant=? AND hash=?",(tenant,sha)).fetchone()
    if not row:
        raise Problem(404,"Original unavailable")
    return base64.b64decode(row[0])


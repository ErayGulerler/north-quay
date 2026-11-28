"""An isolated schema per PostgreSQL test or one temporary SQLite directory."""
import os
import tempfile
import uuid
from pathlib import Path
import store


def isolated_storage(test):
    from unittest.mock import patch
    environment=patch.dict(os.environ,QUAY_PROVIDER="local-receipts")
    environment.start()
    test.addCleanup(environment.stop)
    if not store.PG:
        tmp=tempfile.TemporaryDirectory()
        test.addCleanup(tmp.cleanup)
        old=store.ROOT
        store.ROOT=Path(tmp.name)
        test.addCleanup(setattr,store,"ROOT",old)
        return
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo
    source=store.DSN
    schema="quay_test_"+uuid.uuid4().hex
    with psycopg.connect(source) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    store.DSN=make_conninfo(source,options="-csearch_path="+schema)
    def cleanup():
        store.DSN=source
        with psycopg.connect(source) as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
    test.addCleanup(cleanup)


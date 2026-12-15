"""Stream SQLite backups and import trusted snapshots into empty volumes."""
import os
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

os.umask(0o077)
erp = os.environ["SERVICE"] == "erp"
db = Path("/data/aura.db" if erp else "/data/design.db")


def check(conn):
    if conn.execute("pragma integrity_check").fetchall() != [("ok",)] or conn.execute("pragma foreign_key_check").fetchone():
        raise ValueError("Invalid database")
    if erp:
        from migrate_runtime_schema import require_runtime_schema
        require_runtime_schema(conn)
    else:
        from storage import verify
        verify(conn)
        conn.execute("SELECT username, digest FROM users LIMIT 0")


with tempfile.TemporaryDirectory(dir="/data") as folder:
    path = Path(folder) / "copy.db"
    if sys.argv[1:] == ["export"]:
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as src, closing(sqlite3.connect(path)) as dst:
            src.backup(dst)
            check(dst)
        with path.open("rb") as src:
            shutil.copyfileobj(src, sys.stdout.buffer)
    elif sys.argv[1:] == ["import"]:
        if any(db.parent.glob(db.name + "*")):
            raise ValueError("Requires an empty database volume")
        with path.open("xb") as dst:
            shutil.copyfileobj(sys.stdin.buffer, dst)
        with closing(sqlite3.connect(path)) as conn:
            check(conn)
            with conn:
                conn.execute("DELETE FROM user_sessions" if erp else "UPDATE users SET token=NULL")
        os.link(path, db)
    else:
        raise SystemExit("Expected export or import")

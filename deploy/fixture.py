"""Synthetic login fixture only. Never use for ERP setup."""
import os
import sqlite3
import sys
from pathlib import Path
import migrate_users_roles
from migrate_runtime_schema import REQUIRED_COLUMNS, columns, identifier, migrate

db = Path("/data/aura.db")
db.touch(exist_ok=False)
with sqlite3.connect(db) as conn:
    conn.executescript(Path("schema.sql").read_text())
os.environ["AURA_INITIAL_ADMIN_PASSWORD"] = sys.stdin.readline().strip()
migrate_users_roles.migrate(db)
with sqlite3.connect(db) as conn:
    for table, fields in REQUIRED_COLUMNS.items():
        existing = columns(conn, table)
        if existing:
            for field in fields - existing:
                conn.execute(f"ALTER TABLE {identifier(table)} ADD COLUMN {identifier(field)}")
        else:
            cols = ", ".join(identifier(f) + (" INTEGER PRIMARY KEY" if f in ("id", "code") else "") for f in sorted(fields))
            conn.execute(f"CREATE TABLE {identifier(table)} ({cols})")
migrate(db)

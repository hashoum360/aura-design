import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import click

# Early material schemas lacked catalog FKs. Keep their tables, ids and history.
LINKS = [("unit", "units_of_measure"), ("category", "categories")]


def migrate(c):
    c.execute(
        """CREATE TABLE IF NOT EXISTS users(
        username TEXT PRIMARY KEY, digest TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('viewer','editor','admin')), token TEXT UNIQUE)"""
    )
    c.execute("""INSERT INTO service_price_history(service_id,price_minor)
        SELECT id,price_minor FROM manufacturing_services s WHERE NOT EXISTS
        (SELECT 1 FROM service_price_history WHERE service_id=s.id)""")
    for field, table in LINKS:
        for event in ("INSERT", "UPDATE"):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS material_{field}_{event}
                BEFORE {event} ON materials WHEN NOT EXISTS
                (SELECT 1 FROM {table} WHERE code=NEW.{field})
                BEGIN SELECT RAISE(ABORT,'unknown catalog reference'); END""")
        for event in ("DELETE", "UPDATE OF code"):
            c.execute(
                f"""CREATE TRIGGER IF NOT EXISTS restrict_{field}_{event.split()[0]}
                BEFORE {event} ON {table} WHEN EXISTS
                (SELECT 1 FROM materials WHERE {field}=OLD.code)
                BEGIN SELECT RAISE(ABORT,'catalog in use'); END"""
            )
    verify(c)


def verify(c):
    if (
        c.execute("PRAGMA integrity_check").fetchall()[0][0] != "ok"
        or c.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ValueError("Database integrity check failed")
    for field, table in LINKS:
        if c.execute(f"""SELECT 1 FROM materials m WHERE NOT EXISTS
                (SELECT 1 FROM {table} WHERE code=m.{field})""").fetchone():
            raise ValueError(f"Unresolved legacy {field}. Review original database.")


def snapshot(source, target, restore=False):
    """Use SQLite snapshots and publish only after all checks pass (offline restore)."""
    source, target = Path(source).resolve(), Path(target).absolute()
    if not source.is_file() or source == target.resolve():
        raise ValueError("Choose a distinct source database")
    if restore and any(
        Path(str(target) + s).exists() for s in ("-wal", "-shm", "-journal")
    ):
        raise ValueError("Close SQLite clients and checkpoint before restore")
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        stage = Path(folder) / "snapshot.db"
        stage.touch(mode=0o600)
        with closing(
            sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
        ) as src, closing(sqlite3.connect(stage)) as dst:
            if restore:
                with closing(
                    sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)
                ) as live:
                    schema = "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
                    if (
                        src.execute(schema).fetchall()
                        != live.execute(schema).fetchall()
                    ):
                        raise ValueError("Restore requires matching Aura schema")
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")
            verify(dst)
            dst.execute("UPDATE users SET token=NULL")
            dst.commit()
        if restore:
            os.replace(stage, target)
        else:
            os.link(stage, target)


def install(app, database):
    @app.cli.command("backup")
    @click.argument("path", type=click.Path())
    def backup(path):
        snapshot(database(), path)

    @app.cli.command("restore")
    @click.argument("path", type=click.Path(exists=True))
    @click.confirmation_option(prompt="Server stopped and current database backed up?")
    def restore(path):
        snapshot(path, database(), restore=True)

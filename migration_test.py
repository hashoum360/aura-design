"""Run with an isolated copy of the verified v0.4 app.py as argument."""

import importlib.util
import os
import sys
import subprocess
import sqlite3
import tempfile
from pathlib import Path
from shutil import copyfile


def rows(conn):
    return {
        table: [tuple(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY rowid")]
        for table in (
            "units_of_measure",
            "categories",
            "materials",
            "suppliers",
            "manufacturing_services",
            "price_history",
            "service_price_history",
        )
    }


with tempfile.TemporaryDirectory() as tmp:
    source = copyfile(sys.argv[1], Path(tmp) / "legacy.py")
    spec = importlib.util.spec_from_file_location("legacy", source)
    legacy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    client = legacy.app.test_client()
    data = dict(name_ar="اختبار", name_en="Example")
    for field in ["category", "unit"]:
        client.post("/lookup/" + field, data=data)
    with legacy.connect() as c:
        unit = c.execute(
            "SELECT code FROM units_of_measure WHERE name_en='Example'"
        ).fetchone()[0]
        category = c.execute(
            "SELECT code FROM categories WHERE name_en='Example'"
        ).fetchone()[0]
    client.post("/operations", data=dict(data, kind="supplier", notes="fixture"))
    item = dict(
        data,
        kind="service",
        price="10",
        unit=unit,
        category=category,
        supplier_id=1,
        grain="on",
    )
    for url in ["/", "/operations"]:
        client.post(url, data=item)
        client.post(url, data=dict(item, id=1, price="12.34"))
    client.post("/operations", data=dict(kind="supplier", id=1, toggle=1))
    with legacy.connect() as c:
        before = rows(c)
    assert len(before["price_history"]) == len(before["service_price_history"]) == 2
    assert before["suppliers"][0][-1] == 0
    os.environ["AURA_DB"] = str(legacy.DB)
    if len(sys.argv) > 2:
        subprocess.run(
            [
                sys.executable,
                "-c",
                """import app; c=app.connect(); c.execute("INSERT INTO users VALUES('fixture','unused','viewer',NULL)"); c.commit()""",
            ],
            cwd=sys.argv[2],
            check=True,
        )
        with sqlite3.connect(legacy.DB) as c:
            assert rows(c) == before
            assert (
                c.execute(
                    "SELECT count(*) FROM sqlite_master WHERE name='rule_sets'"
                ).fetchone()[0]
                == 0
            )
    import app

    app.init()
    original_units = before["units_of_measure"]
    before["units_of_measure"] = original_units + [
        (code, a, e, app.key(a), app.key(e), 1)
        for code, a, e in app.catalog.EXTRA_UNITS
        if code not in {row[0] for row in original_units}
    ]
    with app.connect() as c:
        if len(sys.argv) > 2:
            assert tuple(c.execute("SELECT * FROM users").fetchone()) == (
                "fixture",
                "unused",
                "viewer",
                None,
            )
            assert c.execute("SELECT count(*) FROM rule_sets").fetchone()[0] == 0
        assert rows(c) == before
        assert not c.execute("PRAGMA foreign_key_check").fetchall()
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    print(
        "v0.4 migration preserved all rows across seven tables and two initializations"
    )

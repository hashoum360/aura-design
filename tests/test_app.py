import io
import importlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

import app as site


class AuraDesignTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = site.DB
        site.DB = Path(self.tmp.name) / "test.db"
        site.init()
        site.app.config.update(TESTING=True)
        self.client = site.app.test_client()
        with site.connect() as c:
            c.execute("INSERT INTO users VALUES('test','unused','admin','testing')")
        with self.client.session_transaction() as session:
            session.update(token="testing", csrf="test-csrf")

    def post(self, path, data):
        return self.client.post(path, data=dict(data, csrf="test-csrf"))

    def tearDown(self):
        site.DB = self.old_db
        self.tmp.cleanup()

    def count(self, table):
        with site.connect() as conn:
            return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_home_bilingual(self):
        ar = self.client.get("/")
        en = self.client.get("/?lang=en")
        self.assertEqual(ar.status_code, 200)
        self.assertEqual(en.status_code, 200)
        self.assertIn(b'dir="rtl"', ar.data)
        self.assertIn(b'dir="ltr"', en.data)

    def test_idempotent_database_setup(self):
        site.init()
        site.init()
        with site.connect() as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM units_of_measure").fetchone()[0], 14
            )

    def test_custom_unit_and_material_with_price_history(self):
        res = self.post(
            "/lookup/unit", data={"name_ar": "لفة", "name_en": "Roll", "lang": "ar"}
        )
        self.assertEqual(res.status_code, 302)
        with site.connect() as conn:
            code = conn.execute(
                "SELECT code FROM units_of_measure WHERE name_en='Roll'"
            ).fetchone()[0]
        entry = {
            "name_ar": "شريط",
            "name_en": "Band",
            "unit": code,
            "category": "edge",
            "price": "17.50",
            "lang": "ar",
        }
        self.assertEqual(self.post("/", data=entry).status_code, 302)
        with site.connect() as conn:
            row = conn.execute(
                "SELECT id, price_minor FROM materials WHERE name_en='Band'"
            ).fetchone()
            self.assertEqual(row["price_minor"], 1750)
            mid = row["id"]
        self.assertEqual(self.count("price_history"), 1)
        entry.update({"id": str(mid), "price": "18.00"})
        self.assertEqual(self.post("/", data=entry).status_code, 302)
        self.assertEqual(self.count("price_history"), 2)
        self.assertEqual(self.client.get(f"/?history={mid}").status_code, 200)

    def test_duplicate_unit_name_is_blocked(self):
        data = {"name_ar": "لفة", "name_en": "Roll"}
        self.post("/lookup/unit", data=data)
        res = self.post("/lookup/unit", data=data)
        self.assertEqual(res.status_code, 302)
        with site.connect() as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM units_of_measure WHERE name_en='Roll'"
                ).fetchone()[0],
                1,
            )

    def test_unpriced_catalog_and_promotion(self):
        import catalog, costing

        site.init()
        with site.connect() as c:
            services = catalog.pending(c, "service")
            materials = catalog.pending(c, "material")
            self.assertEqual(len(services), 25)
            self.assertEqual(len(materials), 37)
            self.assertEqual(len(set(r["category"] for r in services)), 4)
            self.assertFalse(costing.choices(c)["extras"])
        for table in (
            "price_history",
            "service_price_history",
            "materials",
            "manufacturing_services",
        ):
            self.assertEqual(self.count(table), 0)
        for row, path, table in [
            (services[0], "/operations", "service_price_history"),
            (materials[0], "/", "price_history"),
        ]:
            data = dict(row)
            data.update(
                id="",
                starter=row["id"],
                price="",
                length_mm=2800,
                width_mm=2070,
                thickness_mm=18,
            )
            self.assertEqual(self.post(path, data).status_code, 200)
            self.assertEqual(self.count(table), 0)
            data.update(price="123")
            self.assertEqual(self.post(path, data).status_code, 302)
            self.assertEqual(self.post(path, data).status_code, 200)
            self.assertEqual(self.count(table), 1)
        site.init()
        with site.connect() as c:
            self.assertEqual(len(catalog.pending(c, "service")), 24)
            self.assertEqual(len(catalog.pending(c, "material")), 36)
            self.assertEqual(costing.choices(c)["extras"]["1"]["basis"], "pieces")
            self.assertFalse(costing.choices(c)["cut"])
            self.assertFalse(c.execute("PRAGMA foreign_key_check").fetchall())

    def test_configured_service_snapshot(self):
        import json

        service = dict(
            kind="service",
            name_ar="تجربة",
            name_en="Labour",
            basis="manual",
            unit="hour",
            price="120",
        )
        self.post("/operations", service)
        data = dict(self.fixture, extra_1="1", qty_1="1.25")
        self.assertEqual(self.post("/rules", dict(data, qty_1="")).status_code, 200)
        self.assertEqual(self.post("/rules", data).status_code, 302)
        publish = dict(action="publish", draft=1, generation=1)
        self.assertEqual(self.post("/rules", publish).status_code, 302)
        self.post("/operations", dict(service, id=1, price="200"))
        self.assertEqual(
            self.post("/rules", dict(publish, generation=2)).status_code, 409
        )
        with site.connect() as c:
            cost = json.loads(
                c.execute("SELECT payload FROM rule_revisions").fetchone()[0]
            )["cost"]
        self.assertEqual(cost["total"], 15000)
        self.assertIn(b"150.00", self.client.get("/rules?revision=1").data)
        self.assertIn(b"250.00", self.post("/rules", dict(data, action="preview")).data)
        self.post("/operations", dict(kind="service", id=1, toggle=1))
        self.assertEqual(self.post("/rules", data).status_code, 200)
        self.assertIn(
            b"Unavailable service", self.client.get("/rules?draft=1&lang=en").data
        )

    def test_service_quantities_and_percentage(self):
        import costing

        result = self.interior_example(
            doors="2", gap="2", door_thickness="18", threshold="1900", low="3", high="4"
        )

        def charge(basis):
            lines = [
                dict(key="stock", qty="3", amount=10000),
                dict(key="cut", amount=6000),
                dict(key="tape", amount=5000),
            ]
            available = {
                "extras": {"1": dict(basis=basis, price_minor=1000, unit="piece")}
            }
            costing.extra_services(result, {"extra_1": "1"}, available, lines, [])
            return lines[-1]["amount"]

        with self.assertRaises(costing.InvalidBinding):
            charge("sheets")
        result["materials"] = {p["part"]: {"id": 1} for p in result["panels"]}
        for key, amount in dict(
            pieces=23000,
            sheets=3000,
            doors=2000,
            hinged=2000,
            drawers=2000,
            hinges=8000,
            lighting=906,
            fixed=1000,
            percent=1500,
        ).items():
            self.assertEqual(charge(key), amount, key)
        self.assertEqual(charge("perimeter"), round(result["tape"] / 10))
        self.assertGreater(charge("area"), 0)
        result["front"] = dict(mode="sliding")
        self.assertEqual(charge("sliding"), 2000)
        with self.assertRaises(costing.InvalidBinding):
            charge("hinged")

    def test_board_dimensions_required(self):
        data = {
            "name_ar": "خشب",
            "name_en": "Board",
            "unit": "sheet",
            "category": "board",
            "price": "1200",
        }
        self.assertEqual(self.post("/", data=data).status_code, 200)
        self.assertEqual(self.count("materials"), 0)
        data.update({"length_mm": "2800", "width_mm": "1220", "thickness_mm": "18"})
        self.assertEqual(self.post("/", data=data).status_code, 302)
        self.assertEqual(self.count("materials"), 1)

    def test_supplier_and_service(self):
        supplier = {
            "kind": "supplier",
            "name_ar": "المورد",
            "name_en": "Supplier",
            "phone": "123",
        }
        self.assertEqual(self.post("/operations", data=supplier).status_code, 200)
        self.assertEqual(self.count("suppliers"), 0)
        service = {
            "kind": "service",
            "name_ar": "تقطيع",
            "name_en": "Cutting",
            "unit": "sheet",
            "price": "150",
        }
        self.assertEqual(self.post("/operations", data=service).status_code, 302)
        self.assertEqual(self.count("manufacturing_services"), 1)
        self.assertEqual(self.count("service_price_history"), 1)

    def test_old_materials_table_migrates(self):
        # Restore a previous-version schema and verify additive migration.
        site.DB.unlink()
        with sqlite3.connect(site.DB) as c:
            c.execute(
                "CREATE TABLE materials(id INTEGER PRIMARY KEY, name_ar TEXT NOT NULL, name_en TEXT NOT NULL, unit TEXT NOT NULL, price_minor INTEGER NOT NULL)"
            )
            c.execute(
                "INSERT INTO materials(name_ar,name_en,unit,price_minor) VALUES('قديم','Old','sheet',10000)"
            )
        site.init()
        site.init()
        with site.connect() as c:
            row = c.execute(
                "SELECT price_minor, category, active FROM materials WHERE name_en='Old'"
            ).fetchone()
            self.assertEqual(
                (row["price_minor"], row["category"], row["active"]),
                (10000, "other", 1),
            )
            self.assertEqual(
                c.execute("SELECT COUNT(*) FROM price_history").fetchone()[0], 1
            )

    def test_access_and_csrf(self):
        anon = site.app.test_client()
        for url in ["/", "/operations", "/?history=1"]:
            self.assertIn("/login", anon.get(url).location)
        for path in [
            "/",
            "/operations",
            "/logout",
            "/lookup/unit",
            "/toggle/1",
            "/login",
        ]:
            for data in [{}, {"csrf": "wrong"}]:
                self.assertEqual(self.client.post(path, data=data).status_code, 400)
        with site.connect() as c:
            c.execute("UPDATE users SET role='viewer'")
        for path in ["/", "/operations", "/lookup/unit", "/toggle/1"]:
            self.assertEqual(self.post(path, {}).status_code, 403)
        for path in ["/", "/operations"]:
            self.assertNotIn(b'name="name_ar"', self.client.get(path).data)
        with site.connect() as c:
            c.execute("UPDATE users SET role='editor'")
        self.assertEqual(
            self.post("/lookup/unit", dict(code="sheet", toggle="1")).status_code, 403
        )
        self.assertEqual(
            self.post("/lookup/unit", dict(name_ar="لفة", name_en="Roll")).status_code,
            302,
        )

    def test_session_revocation(self):
        client = site.app.test_client()
        response = client.get("/login")
        for flag in ["HttpOnly", "SameSite=Strict"]:
            self.assertIn(flag, response.headers["Set-Cookie"])
        with client.session_transaction() as session:
            csrf = session["csrf"]
        password = "temporary-password"
        runner = site.app.test_cli_runner()
        result = runner.invoke(
            args=["user", "owner", "admin"], input=(password + "\n") * 2
        )
        self.assertEqual(result.exit_code, 0)
        credentials = dict(username="owner", password="bad", csrf=csrf)
        self.assertIn(b'role="alert"', client.post("/login", data=credentials).data)
        credentials["password"] = password
        self.assertEqual(client.post("/login", data=credentials).status_code, 302)
        with client.session_transaction() as session:
            self.assertNotEqual(session["csrf"], csrf)
            csrf = session["csrf"]
        name = site.app.config["SESSION_COOKIE_NAME"]
        cookie = client.get_cookie(name)
        client.post("/logout", data=dict(csrf=csrf))
        client.set_cookie(name, cookie.value)
        self.assertIn("/login", client.get("/").location)

    def test_history_failure_rolls_back(self):
        for table, path, kind in [
            ("price_history", "/", "material"),
            ("service_price_history", "/operations", "service"),
        ]:
            with site.connect() as c:
                c.execute(
                    f"CREATE TRIGGER fail_{kind} BEFORE INSERT ON {table} BEGIN SELECT RAISE(ABORT,'failure'); END"
                )
            data = dict(
                name_ar="قديم",
                name_en="Old",
                unit="piece",
                price="2",
                category="other",
                kind=kind,
            )
            self.assertEqual(self.post(path, data).status_code, 200)
        for table in [
            "materials",
            "manufacturing_services",
            "price_history",
            "service_price_history",
        ]:
            self.assertEqual(self.count(table), 0)

    def test_inactive_links_and_fk(self):
        with site.connect() as c:
            c.execute(
                "INSERT INTO suppliers(name_ar,name_en,active) VALUES('ت','Test',0)"
            )
        data = dict(
            name_ar="صنف",
            name_en="Item",
            price="1",
            supplier_id="1",
            category="other",
            unit="piece",
            kind="service",
        )
        for url in ["/", "/operations"]:
            self.assertEqual(self.post(url, data).status_code, 200)
            self.assertEqual(
                self.post(url, dict(data, supplier_id="")).status_code, 302
            )
            self.assertEqual(self.post(url, dict(data, id="1")).status_code, 200)
        with site.connect() as c:
            for sql in [
                "UPDATE materials SET category='absent'",
                "DELETE FROM units_of_measure WHERE code='piece'",
                "UPDATE materials SET supplier_id=99",
                "DELETE FROM manufacturing_services",
            ]:
                with self.assertRaises(sqlite3.IntegrityError):
                    c.execute(sql)
            self.assertFalse(c.execute("PRAGMA foreign_key_check").fetchall())

    def test_legacy_supplier_is_private_and_links_survive_price_edits(self):
        with site.connect() as c:
            c.execute(
                "INSERT INTO suppliers(name_ar,name_en,phone) VALUES('قديم','LegacyVendor','99887766')"
            )
        for url, table in [
            ("/", "materials"),
            ("/operations", "manufacturing_services"),
        ]:
            data = dict(
                kind="service",
                name_ar="خدمة",
                name_en="Job",
                unit="piece",
                category="hardware",
                price="4",
            )
            self.assertEqual(
                self.post(url, dict(data, supplier_id="1")).status_code, 200
            )
            self.assertEqual(self.count(table), 0)
            self.assertEqual(self.post(url, data).status_code, 302)
            with site.connect() as c:
                c.execute(f"UPDATE {table} SET supplier_id=1")
            self.assertEqual(
                self.post(url, dict(data, id=1, price="5")).status_code, 302
            )
            with site.connect() as c:
                self.assertEqual(
                    tuple(
                        c.execute(
                            f"SELECT supplier_id,price_minor FROM {table}"
                        ).fetchone()
                    ),
                    (1, 500),
                )
            page = self.client.get(url + "?kind=supplier&edit=1").data
            for marker in (b"LegacyVendor", b"99887766", b"supplier_id"):
                self.assertNotIn(marker, page)
        self.post("/operations", dict(kind="supplier", id=1, toggle=1))
        with site.connect() as c:
            self.assertEqual(c.execute("SELECT active FROM suppliers").fetchone()[0], 1)

    def test_backup_restore(self):
        data = dict(
            name_ar="صنف", name_en="Item", price="1", category="other", unit="piece"
        )
        self.post("/", data)
        self.post("/", dict(data, id="1", price="5.40"))
        runner = site.app.test_cli_runner()
        path = str(site.DB.with_name("copy.db"))
        self.assertEqual(runner.invoke(args=["backup", path]).exit_code, 0)
        self.assertNotEqual(runner.invoke(args=["backup", path]).exit_code, 0)
        self.post("/", dict(data, id="1", price="6"))
        self.assertEqual(runner.invoke(args=["restore", path, "--yes"]).exit_code, 0)
        with site.connect() as c:
            self.assertEqual(
                c.execute("SELECT price_minor FROM materials").fetchone()[0], 540
            )
            self.assertEqual(
                [
                    r[0]
                    for r in c.execute(
                        "SELECT price_minor FROM price_history ORDER BY id"
                    )
                ],
                [100, 540],
            )
            self.assertIsNone(c.execute("SELECT token FROM users").fetchone()[0])
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertFalse(c.execute("PRAGMA foreign_key_check").fetchall())

    def test_reject_bad_restore(self):
        from storage import snapshot

        before = site.DB.read_bytes()
        wrong = site.DB.with_name("wrong.db")
        for content in [b"", b"broken"]:
            wrong.write_bytes(content)
            with self.assertRaises((ValueError, sqlite3.DatabaseError)):
                snapshot(wrong, site.DB, True)
            self.assertEqual(site.DB.read_bytes(), before)
        wrong.write_bytes(before)
        with sqlite3.connect(wrong) as c:
            c.execute(
                "INSERT INTO price_history(material_id,price_minor) VALUES(1234,10)"
            )
        with self.assertRaises(ValueError):
            snapshot(wrong, site.DB, True)
        self.assertEqual(site.DB.read_bytes(), before)

    fixture = dict(
        name_ar="هيكل",
        name_en="Frame",
        joint="between",
        width="1000",
        height="2000",
        depth="600",
        side="18",
        rail="20",
        edge="1",
        trim="2",
        action="save",
    )

    def test_rule_dimensions(self):
        from rules import evaluate

        r = evaluate(self.fixture)
        self.assertEqual(r["tape"], 166480)
        self.assertEqual(r["panels"][1]["blank_length"], 9680)
        self.assertEqual(r["panels"][0]["blank_depth"], 6030)
        full = evaluate(dict(self.fixture, joint="full", rail="20.1", edge="0"))
        self.assertEqual(full["panels"][0]["length"], 19598)
        self.assertEqual(full["panels"][1]["length"], 10000)
        self.assertEqual(full["tape"], 0)
        for key, value in [
            ("joint", "bad"),
            ("trim", "-1"),
            ("side", "1.01"),
            ("width", "36"),
            ("height", "40"),
            ("edge", "600"),
            ("rail", "0"),
        ]:
            with self.assertRaises(ValueError):
                evaluate(dict(self.fixture, **{key: value}))

    def test_rule_permissions_and_conflicts(self):
        def role(value):
            with site.connect() as c:
                c.execute("UPDATE users SET role=?", (value,))

        role("editor")
        self.assertEqual(self.post("/rules", self.fixture).status_code, 302)
        publish = dict(action="publish", draft="1", generation="1")
        self.assertEqual(self.post("/rules", publish).status_code, 403)
        role("admin")
        self.assertEqual(self.post("/rules", publish).status_code, 302)
        self.assertEqual(self.post("/rules", publish).status_code, 409)
        self.assertEqual(
            self.post(
                "/rules", dict(self.fixture, draft="1", generation="1")
            ).status_code,
            409,
        )
        role("viewer")
        self.assertEqual(self.post("/rules", self.fixture).status_code, 403)
        self.assertEqual(self.client.get("/rules?draft=1").status_code, 403)
        self.assertIn(b"964.0", self.client.get("/rules?revision=1").data)

    def test_design_codes_and_independent_copy(self):
        import json

        data = dict(
            self.fixture,
            lang="ar",
            quote_customer="أحمد",
            quote_phone="0105555",
            quote_delivery="oldterms",
            quote_spec="oldspec",
            quote_company="Studio",
            name_en="",
            quote_photo=(io.BytesIO(Path("docs/login.jpg").read_bytes()), "demo.jpg"),
        )
        self.assertEqual(self.post("/rules", data).status_code, 302)
        self.post("/rules", dict(action="publish", draft=1, generation=1))
        with site.connect() as c:
            before = tuple(c.execute("SELECT * FROM rule_sets WHERE id=1").fetchone())
            published = c.execute(
                "SELECT payload FROM rule_revisions WHERE id=1"
            ).fetchone()[0]
        code = json.loads(published)["design_code"]
        self.assertRegex(code, r"^هيكل — أحمد — \d{4}-\d{2}-\d{2} — D0001$")
        for source in ("draft", "revision"):
            page = self.client.get(f"/rules?{source}=1&copy=1").data
            self.assertIn(b'name="draft" value=""', page)
            self.assertIn(b'value="Studio"', page)
            self.assertNotIn(b"0105555", page)
            self.assertNotIn(b"oldterms", page)
            self.assertNotIn(b"oldspec", page)
            self.assertNotIn(b"data:image/jpeg", page)
            self.assertIn(b'value="2000.0"', page)
        copy = dict(
            self.fixture, copying="1", quote_customer="أحمد", height="2100", lang="ar"
        )
        self.assertEqual(
            self.post("/rules", dict(copy, draft="1", generation="2")).status_code, 400
        )
        self.assertEqual(self.post("/rules", copy).status_code, 302)
        with site.connect() as c:
            new = json.loads(
                c.execute("SELECT draft FROM rule_sets WHERE id=2").fetchone()[0]
            )
            self.assertTrue(new["design_code"].endswith("D0002"))
            self.assertNotEqual(code, new["design_code"])
            self.assertEqual(new["inputs"]["height"], 21000)
            self.assertEqual(
                tuple(c.execute("SELECT * FROM rule_sets WHERE id=1").fetchone()),
                before,
            )
            self.assertEqual(
                c.execute("SELECT payload FROM rule_revisions WHERE id=1").fetchone()[
                    0
                ],
                published,
            )
            c.execute("UPDATE users SET role='viewer'")
        self.assertEqual(self.client.get("/rules?revision=1&copy=1").status_code, 403)
        self.assertNotIn("أحمد".encode(), self.client.get("/rules").data)

    def test_design_rename_preserves_published_code(self):
        import json

        self.post("/rules", dict(self.fixture, lang="en", quote_customer="Ali"))
        self.post("/rules", dict(action="publish", draft="1", generation="1"))
        self.post(
            "/rules",
            dict(
                self.fixture,
                draft="1",
                generation="2",
                lang="ar",
                name_en="Wardrobe",
                quote_customer="Mona",
            ),
        )
        with site.connect() as c:
            old = json.loads(
                c.execute("SELECT payload FROM rule_revisions").fetchone()[0]
            )
            current = json.loads(c.execute("SELECT draft FROM rule_sets").fetchone()[0])
        self.assertIn("Frame — Ali", old["design_code"])
        self.assertIn("Wardrobe — Mona", current["design_code"])
        self.assertEqual(current["code_date"], old["code_date"])
        self.assertTrue(current["design_code"].endswith("D0001"))

    def test_rule_history_restore(self):
        from storage import snapshot

        self.post("/rules", self.fixture)
        self.post("/rules", dict(action="publish", draft="1", generation="1"))
        site.init()
        path = site.DB.with_name("history.db")
        snapshot(site.DB, path)
        self.post("/rules", dict(self.fixture, draft="1", generation="2", joint="full"))
        self.post("/rules", dict(action="publish", draft="1", generation="3"))
        self.assertEqual(self.count("rule_revisions"), 2)
        for number, length in [(1, b"964.0"), (2, b"1000.0")]:
            self.assertIn(length, self.client.get(f"/rules?revision={number}").data)
        with site.connect() as c:
            for sql in [
                "UPDATE rule_revisions SET payload='{}'",
                "DELETE FROM rule_revisions",
            ]:
                with self.assertRaises(sqlite3.IntegrityError):
                    c.execute(sql)
        snapshot(path, site.DB, True)
        self.assertEqual(self.count("rule_revisions"), 1)

    def test_accessories_and_exact_division(self):
        from rules import extend, evaluate

        data = dict(
            self.fixture,
            back_thickness="6",
            back_inset="1",
            doors="2",
            gap="2",
            door_thickness="18",
            threshold="1996",
            low="3",
            high="4",
            corners="2",
            lights="2",
            offset="10",
        )

        def calculate(**changes):
            x = dict(data, **changes)
            return extend(x, evaluate(x), {})

        result = calculate()
        self.assertEqual(result["totals"], dict(brackets=8, hinges=6, lighting=18880))
        self.assertEqual(calculate(threshold="1995.9")["totals"]["hinges"], 8)
        self.assertEqual(result["panels"][2]["blank_depth"], 10020)
        self.assertEqual(result["panels"][3]["depth"], 4970)
        for change in [
            dict(doors="3"),
            dict(doors="0"),
            dict(offset="482"),
            dict(high="2"),
            dict(back_inset="500"),
            dict(door_thickness=""),
            dict(low=""),
            dict(gap="1000"),
        ]:
            with self.assertRaises(ValueError):
                calculate(**change)

    def test_board_fit_rotation_and_history(self):
        board = dict(
            name_ar="زان",
            name_en="Beech",
            unit="sheet_new",
            category="board",
            price="100",
            length_mm="1220",
            width_mm="2440",
            thickness_mm="18",
            grain="on",
        )
        self.assertEqual(self.post("/", board).status_code, 302)
        data = dict(self.fixture, side_id="1")
        self.assertEqual(self.post("/rules", data).status_code, 200)
        self.assertEqual(self.count("rule_sets"), 0)
        with site.connect() as c:
            c.execute("UPDATE materials SET grain=0")
        for key in ["rail_id", "back_id", "door_id"]:
            self.assertEqual(
                self.post("/rules", dict(self.fixture, **{key: "1"})).status_code, 200
            )
        self.assertEqual(self.post("/rules", data).status_code, 302)
        self.assertEqual(self.count("rule_sets"), 1)
        publish = dict(action="publish", draft="1", generation="1")
        self.assertEqual(self.post("/rules", publish).status_code, 302)
        with site.connect() as c:
            c.execute("UPDATE materials SET active=0,name_en='Changed'")
        self.assertEqual(
            self.post("/rules", dict(publish, generation="2")).status_code, 409
        )
        self.assertEqual(self.post("/rules", data).status_code, 200)
        self.assertEqual(self.count("rule_revisions"), 1)
        self.assertIn(b"Beech", self.client.get("/rules?lang=en&revision=1").data)
        self.assertIn(b"Unavailable", self.client.get("/rules?lang=en&draft=1").data)

    def test_alpha_one_payload(self):
        import json
        from rules import evaluate

        legacy = evaluate(self.fixture)
        legacy.pop("tape_basis")
        legacy["tape"] = 59280
        for p in legacy["panels"]:
            for key in ("perimeter", "qty", "part"):
                p.pop(key)
        with site.connect() as c:
            c.execute(
                "INSERT INTO rule_sets(name_ar,name_en,draft,generation,author) VALUES('قديم','Old',?,1,'test')",
                (json.dumps(legacy),),
            )
        self.assertIn(b"964.0", self.client.get("/rules?draft=1").data)
        self.assertEqual(
            self.post(
                "/rules", dict(action="publish", draft="1", generation="1")
            ).status_code,
            302,
        )
        self.assertIn(b"964.0", self.client.get("/rules?revision=1").data)
        self.assertIn(b"5928.0 mm", self.client.get("/rules?revision=1").data)

    def test_stock_kerf_and_grain(self):
        from costing import pack

        board = dict(length_mm=100, width_mm=50, grain=1)
        pair = [(500, 500)] * 2
        self.assertEqual(pack(board, pair, 0), (1, 500000, 500000))
        self.assertEqual(pack(board, pair, 1)[0], 2)
        with self.assertRaises(ValueError):
            pack(board, [(500, 1000)], 0)
        board["grain"] = 0
        self.assertEqual(pack(board, [(500, 1000)], 0)[0], 1)
        self.assertEqual(pack(board, [(495, 500)] * 2, 10)[0], 1)

    def test_perimeter_tape_and_labour(self):
        from rules import extend, evaluate
        from costing import estimate

        for trim in ("0", "8.5"):
            data = dict(
                self.fixture, trim=trim, edge="0", cost_tape="1", cost_edging="2"
            )
            result = extend(data, evaluate(data), {})
            self.assertEqual(result["tape"], 166560)
            available = dict(
                tape={"1": dict(price_minor=125)}, edging={"2": dict(price_minor=200)}
            )
            cost = estimate(result, data, available, 32)
            self.assertEqual(
                [(r["key"], r["qty"], r["amount"]) for r in cost["lines"]],
                [("tape", "16.6560", 2082), ("edging", "16.6560", 3331)],
            )
            self.assertEqual(cost["total"], 5413)

    def test_full_cost_and_repricing(self):
        import json

        # All four blanks fit on one sheet. Include tape and a cutting service.
        names = dict(name_ar="اختبار", name_en="Test")
        self.post(
            "/",
            dict(
                names,
                category="board",
                unit="sheet",
                price="250",
                length_mm="4000",
                width_mm="1500",
                thickness_mm="18",
            ),
        )
        self.post("/", dict(names, category="edge", unit="m", price="1.25"))
        self.post("/operations", dict(names, kind="service", unit="piece", price="3"))
        data = dict(
            self.fixture,
            rail="18",
            side_id="1",
            rail_id="1",
            cost_tape="2",
            cost_cut="1",
            kerf="3",
        )
        self.assertEqual(self.post("/rules", data).status_code, 302)
        with site.connect() as c:
            cost = json.loads(c.execute("SELECT draft FROM rule_sets").fetchone()[0])[
                "cost"
            ]
        self.assertEqual(cost["missing"], [])
        self.assertEqual(
            [line["amount"] for line in cost["lines"]], [25000, 2081, 1200]
        )
        self.assertEqual(cost["total"], 28281)
        publish = dict(action="publish", draft="1", generation="1")
        self.assertEqual(self.post("/rules", publish).status_code, 302)
        self.post(
            "/operations", dict(names, kind="service", unit="piece", price="4", id="1")
        )
        self.assertEqual(
            self.post("/rules", dict(publish, generation="2")).status_code, 409
        )
        self.assertIn(b"282.81", self.client.get("/rules?revision=1").data)
        self.assertIn(b"286.81", self.post("/rules", dict(data, action="preview")).data)
        self.assertEqual(self.count("service_price_history"), 2)

    def test_binding_rejection(self):
        names = dict(name_ar="اختبار", name_en="Test")
        with site.connect() as c:
            c.execute(
                "INSERT INTO suppliers(name_ar,name_en,active) VALUES(?,?,0)",
                ("قديم", "Legacy"),
            )
        self.post(
            "/",
            dict(names, category="hardware", unit="piece", price="10"),
        )
        with site.connect() as c:
            c.execute("UPDATE materials SET supplier_id=1 WHERE id=1")
        for binding in [dict(cost_hinges="1"), dict(cost_tape="1"), dict(cost_cut="1")]:
            self.assertEqual(
                self.post("/rules", dict(self.fixture, **binding)).status_code, 200
            )
        data = dict(self.fixture, corners="2", cost_brackets="1")
        self.assertIn(b"80.00", self.post("/rules", dict(data, action="preview")).data)
        self.post("/toggle/1", {})
        self.assertEqual(self.post("/rules", data).status_code, 200)
        self.assertEqual(self.count("rule_sets"), 0)

    def test_linear_rounding_and_optional_services(self):
        from costing import estimate

        result = dict(panels=[], materials={}, totals=dict(lighting=5000), tape=0)
        line = dict(id=1, price_minor=1)
        cost = estimate(result, dict(cost_lighting="1"), dict(lighting={"1": line}), 0)
        self.assertEqual(cost["total"], 1)
        self.assertEqual(cost["missing"], [])
        self.assertEqual(estimate(result, {}, {}, 0)["missing"], ["lighting"])

    def test_compare_sheet_layouts(self):
        from costing import pack, _trial

        board = dict(length_mm=10, width_mm=10, grain=1)
        blanks = [(30, 50), (20, 60), (20, 20)]
        self.assertEqual(_trial(board, blanks, 0, False)[0], 2)
        self.assertEqual(pack(board, blanks, 0), (1, 3100, 10000))

    def test_margin_and_markup(self):
        from costing import pricing, InvalidPrice

        cost = dict(total=25000, missing=[])
        data = dict(transport="30", expenses="20", rate="20")
        self.assertEqual(pricing(cost, dict(data, method="margin"))["sale"], 37500)
        self.assertEqual(pricing(cost, dict(data, method="markup"))["sale"], 36000)
        self.assertEqual(pricing(cost, {})["base"], 25000)
        self.assertNotIn("sale", pricing(cost, {}))
        self.assertNotIn(
            "sale", pricing(dict(cost, missing=["door"]), dict(data, method="margin"))
        )
        self.assertEqual(
            pricing(dict(cost, total=1), dict(method="markup", rate="50"))["profit"], 1
        )
        for form in [
            data,
            dict(method="margin", rate="100"),
            dict(method="markup"),
            dict(expenses="-1"),
            dict(transport="2.001"),
            dict(method="other", rate="0"),
        ]:
            with self.assertRaises(InvalidPrice):
                pricing(cost, form)

    def test_bad_margin_preserves_form(self):
        response = self.post(
            "/rules", dict(self.fixture, method="margin", rate="100", expenses="10.50")
        )
        self.assertIn(b'role="alert"', response.data)
        self.assertIn(b'value="10.50"', response.data)
        self.assertEqual(self.count("rule_sets"), 0)

    def test_layout_bounds_and_spacing(self):
        from costing import pack
        from itertools import combinations

        for fixed in (0, 1):
            layout = []
            blanks = [(420, 300, "side"), (370, 500, "rail"), (300, 260, "door")] * 5
            count, used, _ = pack(
                dict(length_mm=100, width_mm=65, grain=fixed), blanks, 20, layout
            )
            self.assertEqual(len(layout), count)
            self.assertEqual(sum(map(len, layout)), len(blanks))
            self.assertEqual(
                sum(p["w"] * p["h"] for sheet in layout for p in sheet), used
            )
            for sheet in layout:
                for p in sheet:
                    self.assertGreaterEqual(min(p["x"], p["y"]), 0)
                    self.assertLessEqual(p["x"] + p["w"], 1000)
                    self.assertLessEqual(p["y"] + p["h"], 650)
                    if fixed:
                        self.assertFalse(p["rotated"])
                for a, b in combinations(sheet, 2):
                    self.assertTrue(
                        any(
                            x[pos] + x[size] + 20 <= y[pos]
                            for x, y in [(a, b), (b, a)]
                            for pos, size in [("x", "w"), ("y", "h")]
                        )
                    )
        pack(
            dict(length_mm=100, width_mm=65, grain=0), [(600, 900, "side")], 20, layout
        )
        self.assertTrue(layout[0][0]["rotated"])

    def test_export_guards(self):
        self.post("/rules", self.fixture)
        self.post("/rules", dict(action="publish", draft="1", generation="1"))
        for kind in ("quote.pdf", "workshop", "cuts.csv"):
            path = "/revisions/1/" + kind
            self.assertEqual(site.app.test_client().get(path).status_code, 302)
            self.assertEqual(self.client.get(path).status_code, 409)
            self.assertEqual(self.client.get("/revisions/2/" + kind).status_code, 404)

    def test_product_photo_snapshot(self):
        import base64, io, json
        from PIL import Image

        def draft():
            with site.connect() as c:
                return json.loads(
                    c.execute("SELECT draft FROM rule_sets").fetchone()[0]
                )

        img = Image.new("RGB", (2100, 1050), "navy")
        exif = Image.Exif()
        exif[274] = 6
        exif[270] = "PRIVATE LOCATION"
        buf = io.BytesIO()
        img.save(buf, "JPEG", exif=exif)
        buf.seek(0)
        self.assertEqual(
            self.post(
                "/rules", dict(self.fixture, quote_photo=(buf, "camera.JPEG"))
            ).status_code,
            302,
        )
        original = draft()["photo"]
        raw = base64.b64decode(original)
        self.assertNotIn(b"PRIVATE LOCATION", raw)
        with Image.open(io.BytesIO(raw)) as image:
            self.assertEqual(image.size, (800, 1600))
            self.assertFalse(image.getexif())
        self.post("/rules", dict(action="publish", draft="1", generation="1"))
        data = dict(self.fixture, draft="1", generation="2")
        self.assertEqual(self.post("/rules", data).status_code, 302)
        self.assertEqual(draft()["photo"], original)
        with open("docs/login.jpg", "rb") as f:
            self.assertEqual(
                self.post(
                    "/rules", dict(data, generation="3", quote_photo=(f, "product.jpg"))
                ).status_code,
                302,
            )
        self.assertNotEqual(original, draft()["photo"])
        self.assertEqual(
            self.post(
                "/rules", dict(data, generation="4", remove_photo="1")
            ).status_code,
            302,
        )
        self.assertNotIn("photo", draft())
        with site.connect() as c:
            self.assertEqual(
                json.loads(
                    c.execute("SELECT payload FROM rule_revisions").fetchone()[0]
                )["photo"],
                original,
            )

    def test_reject_invalid_product_photos(self):
        import io
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (10, 10)).save(buf, "PNG")
        for raw in [b"not an image", buf.getvalue(), b"x" * (8 * 1024**2 + 1)]:
            r = self.post(
                "/rules", dict(self.fixture, quote_photo=(io.BytesIO(raw), "fake.jpg"))
            )
            self.assertIn(b'role="alert"', r.data)
        self.post(
            "/rules", dict(self.fixture, photo_preview="bogus", photo_signature="wrong")
        )
        self.assertEqual(self.count("rule_sets"), 0)

    def test_published_exports(self):
        import csv, subprocess

        board = dict(
            name_ar="خاص",
            name_en="PRIVATEBOARD",
            category="board",
            unit="sheet",
            length_mm="4000",
            width_mm="1500",
            thickness_mm="18",
            price="253.86",
        )
        self.post("/", board)
        data = dict(
            self.fixture,
            name_en="PRIVATE NOTES",
            edge="0",
            name_ar="SECRET",
            side_id="1",
            rail_id="1",
            rail="18",
            method="markup",
            rate="50",
            expenses="10.14",
            vat="14",
            quote_photo=(io.BytesIO(Path("docs/login.jpg").read_bytes()), "photo.jpg"),
            quote_customer="Sample Client",
            quote_phone="0123456789",
        )
        self.assertEqual(self.post("/rules", data).status_code, 302)
        self.post("/rules", dict(action="publish", draft="1", generation="1"))
        self.post("/", dict(board, id="1", price="900"))
        for lang in ("ar", "en"):
            base = "/revisions/1/"
            response = self.client.get(base + "quote.pdf?lang=" + lang)
            self.assertEqual(response.mimetype, "application/pdf")
            self.assertIn(b"/Subtype /Image", response.data)
            self.assertIn("no-store", response.headers["Cache-Control"])
            output = subprocess.run(
                ["pdftotext", "-", "-"],
                input=response.data,
                stdout=subprocess.PIPE,
                check=True,
            ).stdout.decode()
            self.assertIn("396.00", output)
            self.assertIn("451.44", output)
            self.assertIn("Sample Client", output)
            self.assertIn("0123456789", output)
            self.assertIn("1000.0", output)
            for doc in ("order", "cost"):
                path = base + doc + ".pdf?lang=" + lang
                self.assertEqual(site.app.test_client().get(path).status_code, 302)
                pdf = self.client.get(path)
                self.assertEqual(pdf.mimetype, "application/pdf")
                self.assertNotIn(b"/Subtype /Image", pdf.data)
                txt = subprocess.run(
                    ["pdftotext", "-", "-"],
                    input=pdf.data,
                    capture_output=True,
                    check=True,
                ).stdout.decode()
                self.assertNotIn("Sample Client", txt)
                if doc == "cost":
                    self.assertIn("253.86", txt)
                    self.assertIn("132.00", txt)
                else:
                    self.assertNotIn("253.86", txt)
                    self.assertNotIn("451.44", txt)
            for private in (
                "PRIVATE",
                "SECRET",
                "253.86",
                "10.14",
                "132.00",
                "900.00",
                "264.00",
                "markup",
            ):
                self.assertNotIn(private, output)
            csv_data = self.client.get(base + "cuts.csv?lang=" + lang).data.decode(
                "utf-8-sig"
            )
            rows = list(csv.reader(csv_data.splitlines()))
            self.assertEqual(len(rows), 5)
            self.assertEqual([r[2] for r in rows[1:]], ["1", "2", "3", "4"])
            self.assertNotIn("PRIVATE", csv_data)
            self.assertEqual(
                self.client.get(base + "workshop?lang=" + lang).data.count(
                    b'class="blank"'
                ),
                4,
            )

        for role in ("viewer", "editor"):
            with site.connect() as c:
                c.execute("UPDATE users SET role=? WHERE username='test'", (role,))
            self.assertEqual(self.client.get("/revisions/1/cost.pdf").status_code, 403)
            self.assertNotIn(
                b'id="internal"', self.client.get("/rules?revision=1").data
            )

    def test_tax_and_validity(self):
        from costing import pricing, InvalidPrice

        cost = dict(total=105, missing=[])
        fields = dict(method="markup", rate="0", vat="10")
        self.assertEqual(pricing(cost, fields)["gross"], 116)
        self.assertNotIn("gross", pricing(dict(cost, missing=["side"]), fields))
        for vat in ("100.01", "-1", "NaN"):
            with self.assertRaises(InvalidPrice):
                pricing(cost, dict(fields, vat=vat))

    def test_projection_measurements(self):
        from projections import diagram

        r = self.interior_example(doors="2", gap="2", door_thickness="18")
        front, inside, side, plan = diagram(r)["views"]
        self.assertEqual(front[2:4], (10000, 20000))
        self.assertEqual(side[2:4], (6000, 20000))
        self.assertEqual(plan[2:4], (10000, 6000))
        self.assertEqual(front[4][-1][:4], (5010, 20, 4970, 19960))
        self.assertEqual(len(inside[4]), 9)

    def interior_example(self, **changes):
        from rules import evaluate, extend

        data = dict(
            self.fixture,
            bays="2",
            shelves="2",
            drawers="1",
            face_height="180",
            drawer_gap="2",
            box_height="120",
            box_depth="400",
            wall="18",
            floor="6",
            slide="13",
            lights="1",
            offset="10",
        )
        data.update(changes)
        return extend(data, evaluate(data), {})

    def test_bay_geometry(self):
        result = self.interior_example()
        layout = result["interior"]
        self.assertEqual(layout["bay"], 4730)
        self.assertEqual(sum(layout["openings"]) + layout["stack"] + 400, 19600)
        self.assertLessEqual(max(layout["openings"]) - min(layout["openings"]), 1)
        self.assertEqual(result["totals"], {"slides": 2, "lighting": 9060})
        self.assertEqual(result["tape"], 447180)
        parts = {p["part"]: p for p in result["panels"]}
        self.assertEqual(parts["shelf"]["qty"], 4)
        self.assertEqual(parts["box_end"]["length"], 4110)
        self.assertEqual(parts["bottom"]["length"], 4470)
        self.assertEqual(parts["face"]["blank_length"], 4710)
        self.assertEqual(sum(p["qty"] for p in result["panels"]), 21)

    def test_invalid_interiors(self):
        from interior import InvalidInterior

        for change in [
            dict(width="1000.1"),
            dict(box_depth="581"),
            dict(floor="70"),
            dict(wall="225"),
            dict(drawers="12"),
            dict(slide="0"),
            dict(face_height=""),
            dict(shelves="25"),
            dict(offset="238"),
        ]:
            with self.subTest(change=change), self.assertRaises(InvalidInterior):
                self.interior_example(**change)

    def test_slide_set_price(self):
        from costing import estimate

        result = self.interior_example()
        self.assertIn("slides", estimate(result, {}, {}, 0)["missing"])
        cost = estimate(
            result, {"cost_slides": "3"}, {"slides": {"3": dict(price_minor=1525)}}, 0
        )
        self.assertEqual(cost["total"], 3050)
        self.assertNotIn("slides", cost["missing"])
        self.assertIn("bottom", cost["missing"])

    def test_section_overrides_and_rail(self):
        from costing import estimate

        result = self.interior_example(
            bay_1_shelves="0",
            bay_1_drawers="0",
            bay_1_rod="80",
            rod_diameter="25",
            rod_inset="5",
            finish="wood",
        )
        layout = result["interior"]
        self.assertEqual(layout["total_drawers"], 1)
        self.assertEqual(layout["total_shelves"], 2)
        self.assertEqual(layout["sections"][0]["openings"], [19600])
        self.assertEqual(layout["sections"][1]["shelves"], 2)
        self.assertEqual(result["totals"]["slides"], 1)
        self.assertEqual(result["totals"]["rods"], 4630)
        self.assertEqual(result["totals"]["supports"], 1)
        self.assertEqual(sum(p["qty"] for p in result["panels"]), 13)
        cost = estimate(result, {}, {}, 0)
        self.assertTrue({"rods", "supports"}.issubset(cost["missing"]))
        cost = estimate(
            result,
            dict(cost_rods="1", cost_supports="2"),
            dict(
                rods={"1": dict(id=1, price_minor=10000)},
                supports={"2": dict(id=2, price_minor=500)},
            ),
            0,
        )
        self.assertEqual(cost["total"], 5130)

    def test_section_validation(self):
        from interior import InvalidInterior

        for change in [
            dict(bay_1_drawers="-1"),
            dict(bay_1_shelves="25"),
            dict(bay_2_drawers="12"),
            dict(finish="unknown"),
            dict(body_color="unexpected"),
            dict(bay_1_rod="50"),
        ]:
            with self.assertRaises(InvalidInterior):
                self.interior_example(**change)
        for center, inset in [("12.5", "0"), ("600", "5"), ("80", "237")]:
            with self.assertRaises(InvalidInterior):
                self.interior_example(
                    bay_1_rod=center, rod_diameter="25", rod_inset=inset
                )

    def test_rail_only_bay_and_empty_override(self):
        from rules import evaluate, extend

        data = dict(
            self.fixture,
            bays="2",
            bay_1_rod="100",
            rod_diameter="25",
            rod_inset="0",
            bay_2_shelves="2",
        )
        result = extend(data, evaluate(data), {})
        self.assertEqual(result["totals"], dict(rods=4730, supports=1))
        self.assertEqual(result["interior"]["total_drawers"], 0)
        self.assertEqual(result["interior"]["total_shelves"], 2)

    def test_mixed_widths_and_openings(self):
        result = self.interior_example(
            bay_1_width="400",
            bay_1_heights="300، 400",
            bay_2_rod="100",
            rod_diameter="25",
            rod_inset="5",
        )
        left, right = result["interior"]["sections"]
        self.assertEqual([left["width"], right["width"]], [4000, 5460])
        self.assertEqual(left["openings"], [3000, 4000, 10360])
        self.assertEqual(right["rod_length"], 5360)
        self.assertEqual(result["totals"]["lighting"], 9060)
        lengths = [p["length"] for p in result["panels"] if p["part"] == "shelf"]
        self.assertEqual(lengths, [4000, 5460])
        self.assertEqual(result["tape"], self.interior_example()["tape"])

    def test_reject_bad_bay_sizes(self):
        from interior import InvalidInterior

        for change in [
            dict(bay_1_width="400", bay_2_width="545"),
            dict(bay_1_width="946"),
            dict(bay_1_width="50"),
            dict(bay_1_heights="300"),
            dict(bay_1_heights="800,936"),
            dict(
                bay_1_heights="80,200", bay_1_rod="70", rod_diameter="25", rod_inset="5"
            ),
        ]:
            with self.subTest(change=change), self.assertRaises(InvalidInterior):
                self.interior_example(**change)

    def test_unequal_shelf_stock_and_destinations(self):
        from rules import evaluate, extend
        from costing import estimate
        from documents import cut_csv
        import csv

        data = dict(
            self.fixture, bays="2", shelves="1", bay_1_width="400", shelf_id="1"
        )
        board = dict(
            id=1,
            thickness_mm=20,
            width_mm=610,
            length_mm=500,
            price_minor=1000,
            grain=1,
        )
        with self.assertRaises(ValueError):
            extend(data, evaluate(data), {"1": board})
        board["length_mm"] = 1000
        result = extend(data, evaluate(data), {"1": board})
        result["cost"] = estimate(result, {}, {}, 30)
        self.assertEqual(result["cost"]["total"], 1000)
        from rules import PARTS

        rows = list(
            csv.reader(cut_csv(result, PARTS, "en").decode("utf-8-sig").splitlines())
        )
        self.assertEqual({r[-1]: r[6] for r in rows[1:]}, {"1": "404.0", "2": "550.0"})

    hinged = dict(
        front_mode="hinged",
        door_thickness="18",
        gap="2",
        bay_1_door="left",
        bay_2_door="pair",
        hinge_projection="1.9",
        threshold="1996",
        low="3",
        high="4",
    )
    sliding = dict(
        front_mode="sliding",
        door_thickness="18",
        gap="2",
        overlap="30",
        track_deduction="40",
        track_gap="5",
    )

    def test_bay_hinges(self):
        result = self.interior_example(bay_1_width="400", **self.hinged)
        leaves = result["front"]["leaves"]
        self.assertEqual([p["width"] for p in leaves], [4240, 2840, 2840])
        self.assertEqual([p["side"] for p in leaves], ["left", "left", "right"])
        self.assertEqual(result["totals"]["hinges"], 9)
        self.assertEqual(result["front"]["conflicts"], [])
        self.assertEqual(
            [p["destinations"] for p in result["panels"] if p["part"] == "door"],
            [[1], [2], [2]],
        )
        result = self.interior_example(
            **dict(self.hinged, bay_1_door="open", hinge_projection="2")
        )
        self.assertEqual(result["front"]["conflicts"], [2])

    def test_slider_dimensions_and_access(self):
        result = self.interior_example(**self.sliding)
        self.assertEqual(result["totals"]["tracks"], 19920)
        self.assertEqual(result["totals"]["rollers"], 2)
        self.assertNotIn("hinges", result["totals"])
        a, b = result["front"]["leaves"]
        self.assertEqual(a["x"] + a["width"] - b["x"], 300)
        self.assertEqual(b["height"], 19600)
        self.assertEqual(result["front"]["conflicts"], [1, 2])
        self.assertEqual(
            self.interior_example(bay_1_width="400", **self.sliding)["front"][
                "conflicts"
            ],
            [2],
        )
        self.assertEqual(
            self.interior_example(**dict(self.sliding, overlap="20"))["front"][
                "conflicts"
            ],
            [],
        )

    def test_front_inputs(self):
        for data in [
            dict(self.sliding, overlap="0"),
            dict(self.sliding, track_gap=""),
            dict(self.sliding, track_deduction="2000"),
            dict(self.hinged, threshold="0"),
            dict(self.hinged, bay_2_door="invalid"),
            dict(self.hinged, hinge_projection=""),
        ]:
            with self.assertRaises(ValueError):
                self.interior_example(**data)

    def test_conflict_prevents_publication(self):
        from json import loads

        design = dict(
            self.fixture,
            **self.sliding,
            drawers="1",
            face_height="180",
            drawer_gap="2",
            box_height="120",
            box_depth="400",
            wall="18",
            floor="6",
            slide="13",
            method="markup",
            rate="20",
        )
        self.assertEqual(self.post("/rules", design).status_code, 302)
        with site.connect() as c:
            payload = loads(c.execute("SELECT draft FROM rule_sets").fetchone()[0])
        self.assertEqual(payload["front"]["conflicts"], [1])
        self.assertNotIn("sale", payload["pricing"])
        self.assertEqual(
            self.post(
                "/rules", dict(action="publish", draft="1", generation="1")
            ).status_code,
            409,
        )
        self.assertEqual(self.count("rule_revisions"), 0)

    def test_slider_hardware_cost(self):
        from costing import estimate

        result = self.interior_example(**self.sliding)
        cost = estimate(
            result,
            dict(cost_tracks="1", cost_rollers="2"),
            dict(
                tracks={"1": dict(price_minor=1000)},
                rollers={"2": dict(price_minor=250)},
            ),
            0,
        )
        self.assertEqual(cost["total"], 2492)
        self.assertFalse(set(cost["missing"]) & {"tracks", "rollers", "hinges"})

    def test_full_door_quote_single_page(self):
        import subprocess
        import documents

        data = dict(
            pricing=dict(sale=1275000),
            cost=dict(missing=[]),
            inputs=dict(width=18000, height=24000, depth=6000),
            interior=dict(
                bays=2, shelves=2, drawers=1, total_shelves=2, total_drawers=2, rods=1
            ),
            front=dict(mode="sliding"),
            options=dict(doors=2, back_thickness=6),
        )
        with site.app.app_context():
            for lang in ["ar", "en"]:
                html = documents.quote_html(
                    dict(id=18, created="2026-12-13"), data, lang
                )
                self.assertIn("جرار" if lang == "ar" else "Sliding", html)
                doc = documents.HTML(string=html).render()
                self.assertEqual(len(doc.pages), 1)
                text = subprocess.run(
                    ["pdftotext", "-", "-"],
                    input=doc.write_pdf(),
                    stdout=subprocess.PIPE,
                    check=True,
                ).stdout
                self.assertIn(b"12750.00", text)


if __name__ == "__main__":
    unittest.main()

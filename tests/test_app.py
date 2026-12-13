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
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM units_of_measure").fetchone()[0], 9)

    def test_custom_unit_and_material_with_price_history(self):
        res = self.client.post("/lookup/unit", data={"name_ar": "لفة", "name_en": "Roll", "lang": "ar"})
        self.assertEqual(res.status_code, 302)
        with site.connect() as conn:
            code = conn.execute("SELECT code FROM units_of_measure WHERE name_en='Roll'").fetchone()[0]
        entry = {
            "name_ar": "شريط", "name_en": "Band", "unit": code,
            "category": "edge", "price": "17.50", "lang": "ar"
        }
        self.assertEqual(self.client.post("/", data=entry).status_code, 302)
        with site.connect() as conn:
            row = conn.execute("SELECT id, price_minor FROM materials WHERE name_en='Band'").fetchone()
            self.assertEqual(row["price_minor"], 1750)
            mid = row["id"]
        self.assertEqual(self.count("price_history"), 1)
        entry.update({"id": str(mid), "price": "18.00"})
        self.assertEqual(self.client.post("/", data=entry).status_code, 302)
        self.assertEqual(self.count("price_history"), 2)
        self.assertEqual(self.client.get(f"/?history={mid}").status_code, 200)

    def test_duplicate_unit_name_is_blocked(self):
        data = {"name_ar": "لفة", "name_en": "Roll"}
        self.client.post("/lookup/unit", data=data)
        res = self.client.post("/lookup/unit", data=data)
        self.assertEqual(res.status_code, 302)
        with site.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM units_of_measure WHERE name_en='Roll'").fetchone()[0], 1)

    def test_board_dimensions_required(self):
        data = {"name_ar":"خشب","name_en":"Board","unit":"sheet","category":"board","price":"1200"}
        self.assertEqual(self.client.post("/", data=data).status_code, 200)
        self.assertEqual(self.count("materials"), 0)
        data.update({"length_mm":"2800","width_mm":"1220","thickness_mm":"18"})
        self.assertEqual(self.client.post("/", data=data).status_code, 302)
        self.assertEqual(self.count("materials"), 1)

    def test_supplier_and_service(self):
        supplier = {"kind":"supplier", "name_ar":"المورد", "name_en":"Supplier", "phone":"123"}
        self.assertEqual(self.client.post("/operations", data=supplier).status_code, 302)
        with site.connect() as conn:
            sid = conn.execute("SELECT id FROM suppliers").fetchone()[0]
        service = {"kind":"service", "name_ar":"تقطيع", "name_en":"Cutting",
                   "unit":"sheet", "price":"150", "supplier_id":str(sid)}
        self.assertEqual(self.client.post("/operations", data=service).status_code, 302)
        self.assertEqual(self.count("manufacturing_services"), 1)
        self.assertEqual(self.count("service_price_history"), 1)

    def test_old_materials_table_migrates(self):
        # Restore a previous-version schema and verify additive migration.
        site.DB.unlink()
        with sqlite3.connect(site.DB) as c:
            c.execute("CREATE TABLE materials(id INTEGER PRIMARY KEY, name_ar TEXT NOT NULL, name_en TEXT NOT NULL, unit TEXT NOT NULL, price_minor INTEGER NOT NULL)")
            c.execute("INSERT INTO materials(name_ar,name_en,unit,price_minor) VALUES('قديم','Old','sheet',10000)")
        site.init()
        site.init()
        with site.connect() as c:
            row = c.execute("SELECT price_minor, category, active FROM materials WHERE name_en='Old'").fetchone()
            self.assertEqual((row["price_minor"],row["category"],row["active"]),(10000,"other",1))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM price_history").fetchone()[0],1)

if __name__ == "__main__":
    unittest.main()

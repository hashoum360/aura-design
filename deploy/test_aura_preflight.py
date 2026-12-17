from aura_preflight import APPS,rehearse
import sqlite3
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path


class TestRehearsal(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.db = self.tmp/'live'/'test.db'
        self.db.parent.mkdir()

    def test_wal(self):
        for name,folder,filename,_,required in APPS:
            src = self.db.parent/filename
            con = sqlite3.connect(src)
            self.addCleanup(con.close)
            con.execute('PRAGMA journal_mode=WAL')
            for table in required.split():
                con.execute(f'CREATE TABLE {table}(id INTEGER)')
            con.execute('INSERT INTO materials VALUES (4)' if name=='Design' else 'INSERT INTO sales_orders VALUES (4)')
            con.commit()
            before = src.read_bytes()
            (self.tmp/name).mkdir()
            rehearse(src,self.tmp/name,name,required)
            self.assertEqual(before,src.read_bytes())
            out = sqlite3.connect(self.tmp/name/'AuraData'/name/filename)
            self.addCleanup(out.close)
            self.assertEqual(out.execute('SELECT * FROM '+required.split()[0]).fetchall(),[(4,)])

    def test_missing(self):
        with self.assertRaises(ValueError):
            rehearse(self.db,self.tmp/'wrong','ERP','sales_orders')
        self.assertFalse(self.db.exists())

    def test_wrong_schema(self):
        db = sqlite3.connect(self.db)
        db.execute('create table unrelated(id)')
        db.close()
        (self.tmp/'wrong').mkdir()
        with self.assertRaises(ValueError):
            rehearse(self.db,self.tmp/'wrong','ERP','sales_orders')

    def test_bad_fk(self):
        db = sqlite3.connect(self.db)
        db.executescript('create table parent(id primary key);create table child(id references parent(id));insert into child values(99);')
        db.close()
        with self.assertRaisesRegex(ValueError,'foreign key'):
            (self.tmp/'scratch').mkdir()
            rehearse(self.db,self.tmp/'scratch','ERP','child')

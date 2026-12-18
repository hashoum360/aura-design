import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
import aura_move as m


class Move(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.old=root/'archive'
        self.old.mkdir()
        self.pairs=[]
        for name in ['erp','design']:
            src=root/(name+'.db')
            with closing(sqlite3.connect(src)) as db:
                db.execute('pragma journal_mode=WAL')
                db.execute('create table test(v)')
                db.execute('insert into test values(1)')
                db.commit()
            self.pairs.append((src,root/name/src.name,'test'))

    def test_switch(self):
        m.transfer(self.pairs,self.old)
        for src,dst,_ in self.pairs:
            self.assertTrue(src.is_symlink())
            with closing(sqlite3.connect(src)) as writer, closing(sqlite3.connect(dst)) as reader:
                writer.execute('insert into test values(2)')
                writer.commit()
                self.assertEqual(reader.execute('select sum(v) from test').fetchone()[0],3)
            with closing(sqlite3.connect(self.old/src.name)) as old:
                self.assertEqual(old.execute('select sum(v) from test').fetchone()[0],1)

    def test_rollback(self):
        swap=m.swap
        def fail(a,b):
            if a.name=='design.db':
                raise OSError('second exchange failed')
            swap(a,b)
        with patch.object(m,'swap',fail),self.assertRaises(OSError):
            m.transfer(self.pairs,self.old)
        for src,_,_ in self.pairs:
            self.assertTrue(src.is_file() and not src.is_symlink())

    def test_conflict(self):
        dst=self.pairs[1][1]
        dst.parent.mkdir(mode=0o700)
        dst.write_bytes(b'keep')
        with self.assertRaises(FileExistsError):
            m.transfer(self.pairs,self.old)
        self.assertEqual(dst.read_bytes(),b'keep')
        self.assertFalse(self.pairs[0][0].is_symlink())

    def test_open(self):
        with self.pairs[0][0].open(),self.assertRaises(RuntimeError):
            m.transfer(self.pairs,self.old)

    def test_maintenance_failure(self):
        data=self.old/'private'
        with patch.object(m,'DATA',data),patch.object(m.subprocess,'run'),patch.object(
                m,'units') as units,patch.object(m,'system') as system,patch.object(
                m,'status',side_effect=lambda user,n:'active' if n.endswith('.timer') else 'inactive'),patch.object(
                m,'transfer',side_effect=RuntimeError('interrupted')),self.assertRaises(RuntimeError):
            m.migrate()
        self.assertEqual([call.args[0] for call in system.call_args_list],['stop','start'])
        self.assertEqual([call.args[1] for call in units.call_args_list],['stop','start'])
        self.assertEqual(units.call_args_list[0].args[2:],units.call_args_list[1].args[2:])

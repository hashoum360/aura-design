from aura_isolate import attach,git,audit
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


class Isolation(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base=Path(temp.name)
        self.home=base/'home'
        self.app=self.home/'Documents/aura-design'
        self.app.mkdir(parents=True)
        self.ref=base/'ref'
        self.ref.mkdir()
        for d,path in [(self.home,'Documents/Auraerp/aura.db'),(self.ref,'security.py')]:
            git(d,'init','-b','main')
            (d/path).parent.mkdir(parents=True,exist_ok=True)
            (d/path).write_text('old')
            git(d,'add',path)
            git(d,'-c','user.name=fixture','-c','user.email=fixture@example.org','commit','-m','fixture')
        for name in ('security.py','app.py','aura_design.db'):
            (self.app/name).write_text('production')
        self.rev=git(self.ref,'rev-parse','HEAD')

    def test_parent_and_live_data(self):
        index=self.home/'.git/index'
        before=index.read_bytes()
        audit(self.home,[git(self.home,'rev-parse','HEAD')])
        attach(self.home,self.app,self.ref.as_uri(),self.rev)
        self.assertEqual(before,index.read_bytes())
        for name in ('security.py','app.py','aura_design.db'):
            self.assertEqual((self.app/name).read_text(),'production')
        self.assertEqual(git(self.app,'diff','--name-only'),'security.py')
        self.assertTrue(git(self.app,'check-ignore','aura_design.db'))
        with self.assertRaises(RuntimeError):
            attach(self.home,self.app,self.ref.as_uri(),self.rev)

    def test_changed_revision(self):
        with self.assertRaises(RuntimeError):
            attach(self.home,self.app,self.ref.as_uri(),'0'*40)
        self.assertFalse((self.app/'.git').exists())

    def test_tracked_design(self):
        git(self.home,'add','Documents/aura-design/app.py')
        with self.assertRaises(RuntimeError):
            attach(self.home,self.app,self.ref.as_uri(),self.rev)
        self.assertFalse((self.app/'.git').exists())

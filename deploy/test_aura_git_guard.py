from aura_git_guard import git,prepare,apply,BRANCH
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


class TestGuard(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name).resolve()
        self.erp=self.home/'Documents/Auraerp'
        self.erp.mkdir(parents=True)
        git(self.home,'init','-b','main')
        for name in ('aura.db','aura-desktop.log','core.py','sales.py','static/aura-preferences.js'):
            p=self.erp/name
            p.parent.mkdir(exist_ok=True)
            p.write_text('old')
        (self.home/'other').write_text('keep')
        git(self.home,'add','.')
        git(self.home,'commit','-m','home')
        git(self.erp,'init','-b','main')
        git(self.erp,'commit','--allow-empty','-m','local')
        self.prev=git(self.erp,'rev-parse','HEAD')
        git(self.erp,'add','.')
        tree=git(self.erp,'write-tree')
        self.up=git(self.erp,'commit-tree',tree,'-m','remote')
        git(self.erp,'update-ref','refs/remotes/origin/main',self.up)
        git(self.erp,'read-tree','HEAD')
        (self.erp/'aura.db').write_bytes(b'live')
        (self.home/'other').write_text('edited')

    def plans(self):
        return [prepare(self.home,'home',''),prepare(self.erp,'erp',self.prev,self.up)]

    def test_switch(self):
        apply(self.plans())
        self.assertEqual((self.erp/'aura.db').read_bytes(),b'live')
        self.assertEqual(git(self.home,'ls-files'),'other')
        self.assertEqual(git(self.home,'diff','--name-only'),'other')
        self.assertEqual(git(self.erp,'rev-parse','main'),self.prev)
        self.assertEqual(git(self.erp,'rev-parse','HEAD^'),self.up)
        self.assertEqual(git(self.erp,'status','--porcelain'),'')
        self.assertEqual(git(self.home,'symbolic-ref','HEAD'),BRANCH)

    def test_rollback(self):
        plans=self.plans()
        (self.erp/'.git/info/exclude').write_text('concurrent change')
        with self.assertRaises(RuntimeError):
            apply(plans)
        self.assertEqual(git(self.home,'symbolic-ref','HEAD'),'refs/heads/main')
        self.assertIn('Documents/Auraerp/aura.db',git(self.home,'ls-files'))
        self.assertEqual((self.erp/'aura.db').read_bytes(),b'live')

    def test_staged(self):
        git(self.home,'add','other')
        with self.assertRaises(RuntimeError):
            self.plans()

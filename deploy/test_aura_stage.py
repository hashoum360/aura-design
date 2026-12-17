import tempfile
from pathlib import Path
import unittest
from aura_stage import git,stage,inspect,compare


class TestStage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root/'src'
        self.src.mkdir()
        git(self.src,'init','-b','main')
        for name in ['aura.db','aura-desktop.log','core.py','aura_design.db','a.txt']:
            (self.src/name).write_text('fixture')
        git(self.src,'add','.')
        git(self.src,'-c','user.name=fixture','-c','user.email=fixture@example.com','commit','-m','fixture')
        self.rev = git(self.src,'rev-parse','HEAD')

    def test_reference(self):
        ref = self.root/'ref'
        stage(ref,self.src.as_uri(),self.rev)
        self.assertFalse((ref/'aura.db').exists())
        self.assertTrue((ref/'core.py').exists())
        self.assertIn('disabled:',git(ref,'remote','get-url','--push','origin'))
        (self.src/'core.py').write_text('local')
        self.assertEqual(compare(self.src,ref)['changed'],['core.py'])
        self.assertEqual((self.src/'aura.db').read_text(),'fixture')

    def test_parent(self):
        sub = self.src/'design'
        sub.mkdir()
        self.assertIn('PARENT',inspect(sub))

    def test_changed_upstream(self):
        with self.assertRaises(RuntimeError):
            stage(self.root/'ref',self.src.as_uri(),'0'*40)

    def test_home_repo(self):
        from aura_stage import workspace,home_index
        from unittest.mock import patch
        from io import StringIO
        home = self.src
        file = home/'.config/aura-watch/telegram.json'
        file.parent.mkdir(parents=True)
        file.write_text('hidden-value')
        git(home,'add','.config/aura-watch/telegram.json')
        before = (home/'.git/index').read_bytes()
        with patch('sys.stdout',new_callable=StringIO) as out:
            home_index(home)
        self.assertNotIn('hidden-value',out.getvalue())
        self.assertIn('sensitive patterns: 1',out.getvalue())
        self.assertEqual(before,(home/'.git/index').read_bytes())
        tmp = workspace(home,self.root)
        self.assertFalse(tmp.is_relative_to(home))
        self.assertEqual(tmp.stat().st_mode & 0o777,0o700)
        stage(tmp/'ref',self.src.as_uri(),self.rev)
        self.assertEqual(before,(home/'.git/index').read_bytes())

    def test_reject_nested_tmp(self):
        from aura_stage import workspace
        with self.assertRaises(SystemExit):
            workspace(self.src,self.src)
        with self.assertRaises(SystemExit):
            workspace(self.root/'elsewhere',self.src)

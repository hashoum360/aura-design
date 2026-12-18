import tempfile
import sqlite3
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from contextlib import closing
import aura_update as a


class UpdateTests(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for key,value in [('HOME',self.root),('ROOT',self.root)]:
            p=patch.object(a,key,value)
            p.start()
            self.addCleanup(p.stop)
        self.changes={}
        for n in a.APPS:
            live,db=a.local(n)
            live.mkdir(parents=True)
            db.parent.mkdir(parents=True)
            with closing(sqlite3.connect(db)) as c:
                c.execute('create table data(id)')
            (live/db.name).symlink_to(db)
            (live/'VERSION').write_bytes(b'old')
            self.changes[n]={'VERSION':(b'old',b'new')}
        self.live,self.db=a.local('erp')

    def test_protected(self):
        for p in ['aura.db','aura_design.db','static/../db.py','security.py','deploy/tailscale_aura.py',
                  '.env','requirements.txt','migrate_assets.py','static/uploads/photo.png','static/foo.db']:
            self.assertFalse(a.managed(p),p)

    def test_symlink(self):
        (self.live/'fake.py').symlink_to(self.db)
        with self.assertRaises(RuntimeError):
            a.filedata(self.live/'fake.py')

    def test_plan_and_conflict(self):
        def git(*args):
            return a.git(self.live,'-c','user.email=x@localhost','-c','user.name=x',*args)
        git('init','-b','main')
        git('add','VERSION')
        git('commit','-m','original')
        base=git('rev-parse','HEAD').decode().strip()
        v=self.live/'VERSION'
        v.write_bytes(b'new')
        git('commit','-am','change')
        v.write_bytes(b'old')
        self.assertEqual(a.plan('erp',base,self.live)[1],self.changes['erp'])
        v.write_bytes(b'edited locally')
        with self.assertRaises(RuntimeError):
            a.plan('erp',base,self.live)
        self.assertEqual(v.read_bytes(),b'edited locally')

    def deploy(self,changes,fail=False):
        prev=a.state()
        with patch.object(a,'guard'),patch.object(a,'service'),patch.object(a.subprocess,'run'),patch.object(a,'health') as health:
            if fail:
                health.side_effect=[None,None,None,RuntimeError('design down'),None,None]
            a.deploy(changes,{'erp':'e','design':'d'},prev)

    def test_joint_failure_restores_both(self):
        with self.assertRaisesRegex(RuntimeError,'design down'):
            self.deploy(self.changes,True)
        for name in a.APPS:
            p,d=a.local(name)
            self.assertEqual((p/'VERSION').read_bytes(),b'old')
            self.assertTrue((p/d.name).samefile(d))
        self.assertIsNone(a.state()['last'])

    def test_manual_rollback(self):
        self.changes['erp']['new.py']=(None,b'hello')
        self.deploy(self.changes)
        last=self.root/a.state()['last']
        self.assertTrue((last/'erp.db').exists())
        self.deploy(a.reverse(last))
        self.assertFalse((self.live/'new.py').exists())
        self.assertEqual((self.live/'VERSION').read_bytes(),b'old')

    def test_later_edits_preserved(self):
        self.deploy(self.changes)
        (self.live/'VERSION').write_bytes(b'custom')
        with self.assertRaises(RuntimeError):
            a.reverse(self.root/a.state()['last'])

    def test_telegram_failure(self):
        with patch.object(a.urllib.request,'urlopen') as remote:
            a.notify('test')
            remote.assert_not_called()

class MetadataTests(TestCase):
    def test_ignore_read_only(self):
        with tempfile.TemporaryDirectory() as d, patch.object(a,'local',return_value=(Path(d),None)), patch.object(a,'git',return_value=b'expected'), patch.object(a,'tree') as tree:
            entry={'.gitignore':('100644','blob','oid')}
            tree.side_effect=[{},entry]*4
            p=Path(d)/'.gitignore'
            with self.assertRaises(RuntimeError):
                a.plan('erp','old',d)
            p.write_bytes(b'custom')
            with self.assertRaises(RuntimeError):
                a.plan('erp','old',d)
            self.assertEqual(p.read_bytes(),b'custom')
            p.write_bytes(b'expected')
            self.assertEqual(a.plan('erp','old',d)[1],{})
            p.rename(Path(d)/'target')
            p.symlink_to('target')
            with self.assertRaises(RuntimeError):
                a.plan('erp','old',d)

    def test_sync_only_without_edits(self):
        with tempfile.TemporaryDirectory() as d, patch.object(a,'ROOT',Path(d)), patch.object(a,'guard'), patch.object(a,'git'), patch.object(a,'plan') as plan:
            initial=dict(a.state(),last='prior')
            a.save(a.ROOT/a.STATE,initial)
            plan.return_value=('new',{'VERSION':(b'x',b'y')})
            with self.assertRaises(RuntimeError):
                a.execute('sync',False)
            self.assertEqual(a.state(),initial)
            plan.return_value=('new',{})
            a.execute('check',False)
            self.assertEqual(a.state(),initial)
            a.execute('sync',False)
            self.assertEqual(a.state(),dict(versions={'erp':'new','design':'new'},last='prior'))

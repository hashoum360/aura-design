import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import aura_vault as v


def status(active='inactive', result='success', code=0, pid=0):
    return (f'ActiveState={active}\nResult={result}\nMainPID={pid}\n'
            f'ExecMainCode=1\nExecMainStatus={code}\nExecMainPID=99999999')


class StopTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/'test.mv.db'
        self.db.write_bytes(b'example')
        db = patch.object(v, 'h2', self.db)
        db.start()
        self.addCleanup(db.stop)

    def test_java_term(self):
        with patch.object(v,'output',return_value=status('failed','exit-code',143)):
            v.confirm_stopped(99999999)

    def test_delayed_stop(self):
        with patch.object(v,'output',side_effect=[status('deactivating'),status()]), patch('time.sleep'):
            v.confirm_stopped(99999999)

    def test_refuse(self):
        for raw in [status('active'), status('failed','exit-code',1),
                    status('failed','timeout',143), status(pid=42)]:
            with patch.object(v,'output',return_value=raw), self.assertRaises(RuntimeError):
                v.confirm_stopped(99999999)

    def test_open_file(self):
        with self.db.open(), patch.object(v,'output',return_value=status()), self.assertRaises(RuntimeError):
            v.confirm_stopped(99999999)

    def test_cycle(self):
        import subprocess
        import sys
        with subprocess.Popen([sys.executable,'-c',
                'import sys,time; f=open(sys.argv[1]); print(1, flush=True); time.sleep(3)',
                self.db], stdout=subprocess.PIPE) as child:
            child.stdout.readline()
            pid = child.pid
            calls = []

            def service(*args):
                calls.append(args[2])
                if args[2] == 'stop':
                    child.terminate()
                    child.wait()

            root = self.db.parent/'vault'
            root.mkdir()
            with patch.object(v,'run',service), patch.object(v,'wait_ready'), patch.object(
                    v,'output',side_effect=[str(pid),status(),status()]), patch.object(
                    v,'root',root), patch.object(v,'marker',root/'flag'):
                v.metabase()
                self.assertEqual((root/self.db.name).read_bytes(),b'example')
                self.assertEqual(calls,['stop','start'])

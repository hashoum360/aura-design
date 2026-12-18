import unittest
import tempfile
from unittest.mock import patch
from pathlib import Path
import aura_versions as v

status = ''.join(k+' '+'a'*40+' /db link OK\nVersion: 1.0\n' for k in v.APPS)


class Versions(unittest.TestCase):
    def test_local_error(self):
        self.assertEqual(v.inspect('erp','')[0], 'local-error')

    def test_invalid(self):
        with self.assertRaises(ValueError):
            v.version('1\nmessage')

    def test_changes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(v,'BASE',Path(tmp)), patch.object(v,'STATE',Path(tmp)/'state'), patch.object(v,'run',return_value=status), patch.object(v,'remote') as remote, patch.object(v,'send') as send:
            remote.return_value = ('a'*40,'1.0')
            v.check(True)
            send.assert_not_called()
            remote.return_value = ('b'*40,'1.0')
            v.check(False)
            send.assert_not_called()
            send.side_effect = RuntimeError()
            with self.assertRaises(RuntimeError):
                v.check(True)
            send.side_effect = None
            v.check(True)
            v.check(True)
            self.assertEqual(send.call_count,2)
            remote.side_effect = TimeoutError()
            self.assertEqual(v.check(True),1)
            self.assertEqual(v.check(True),1)
            self.assertEqual(send.call_count,3)
            remote.side_effect = None
            remote.return_value = ('a'*40,'1.0')
            v.check(True)
            self.assertEqual(send.call_count,4)

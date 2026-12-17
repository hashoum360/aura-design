import subprocess
import unittest
from unittest.mock import patch, Mock
import aura_vault as v

TIMEOUT = ('Fatal: unable to open repository at rclone:gdrive:AuraBackups/Restic: '
           'error talking HTTP to rclone: context deadline exceeded')


@patch.object(v, 'key', Mock(**{'stat.return_value.st_mode': 0o600, 'stat.return_value.st_size': 64}))
@patch.object(v.time, 'sleep')
@patch.object(v.subprocess, 'run')
class CloudTests(unittest.TestCase):
    def test_recovery(self, run, sleep):
        run.side_effect = [subprocess.CompletedProcess([], 1, stderr=TIMEOUT),
                           subprocess.CompletedProcess([], 0, stderr='')]
        v.rest('cloud', 'backup', '.')
        sleep.assert_called_once_with(15)
        self.assertIn('rclone.timeout=5m', run.call_args.args[0])
        self.assertEqual(run.call_count, 2)

    def test_bounded(self, run, sleep):
        run.return_value = subprocess.CompletedProcess([], 1, stderr=TIMEOUT)
        with self.assertRaises(subprocess.CalledProcessError):
            v.rest('cloud', 'check')
        self.assertEqual(run.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_other_failure(self, run, sleep):
        run.return_value = subprocess.CompletedProcess([], 3, stderr='partial backup')
        with self.assertRaises(subprocess.CalledProcessError):
            v.rest('cloud', 'backup', '.')
        sleep.assert_not_called()

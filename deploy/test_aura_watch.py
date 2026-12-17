import datetime
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import aura_watch as w


class Monitoring(unittest.TestCase):
    def test_thresholds(self):
        state = {}
        for expected in [[],['AuraERP'],['AuraERP','RAM']]:
            state = w.evaluate({'RAM':False,'AuraERP':False},state,datetime.datetime.now())
            self.assertEqual(state['alarms'],expected)
        self.assertEqual(w.evaluate({'RAM':True,'AuraERP':True},state,datetime.datetime.now())['alarms'],[])

    def test_maintenance(self):
        self.assertEqual(w.evaluate({'Metabase':None},{},datetime.datetime.now())['alarms'],[])

    def test_backup(self):
        for result,expected in [('failed',False),('activating',None),('inactive',True)]:
            with patch.object(w,'cmd',side_effect=['active',result,'cloud OK']):
                self.assertIs(w.job_ok('cloud'),expected)

    def test_stale(self):
        with patch.object(w,'cmd',side_effect=['active','inactive','']):
            self.assertFalse(w.job_ok('cloud'))

    def test_delivery(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(w,'state',Path(tmp)/'state'), patch.object(
                w,'secret',Path(tmp)/'secret'), patch.object(w,'telegram') as send, patch.object(w,'collect') as read:
            w.write(w.secret,json.dumps({'token':'fake','chat':1}))
            w.write(w.state,json.dumps({'day':datetime.date.today().isoformat()}))
            for ok in [False,False,False,True,True]:
                read.return_value = ({'AuraERP':ok},[1,2],'test')
                w.monitor()
            self.assertEqual(send.call_count,2)
            self.assertIn('عاد للعمل',send.call_args.kwargs['text'])

    def test_units(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path,'home',return_value=Path(tmp)), patch.object(
                w,'base',Path(tmp)), patch.object(w,'monitor'),patch.object(w.subprocess,'run'):
            w.install()
            self.assertIn('OnUnitActiveSec=2min',(Path(tmp)/'.config/systemd/user/aura-watch.timer').read_text())

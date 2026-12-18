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

class CloudMode(unittest.TestCase):
    def test_retired(self):
        old = {'alarms':list(w.retired)+['نسخ وفحص cloud']}
        self.assertEqual(w.evaluate({},old,datetime.datetime.now())['alarms'],['نسخ وفحص cloud'])
        self.assertEqual(set(w.jobs),{'hourly','metabase','cloud','test-cloud','review-cloud'})

    def test_health(self):
        import ssd_probe
        data = dict(model_name='CT480BX500SSD1',smart_status={'passed':True},temperature={'current':25},
                    ata_smart_attributes={'table':[dict(id=i,raw={'value':0}) for i in (5,187,197,198)]})
        self.assertTrue(all(ssd_probe.assess(data,0).values()))
        data['ata_smart_attributes']['table'][2]['raw']['value']=1
        self.assertFalse(ssd_probe.assess(data,0)['media'])
        data['temperature']['current']=65
        self.assertFalse(ssd_probe.assess(data,0)['temperature'])
        with self.assertRaises(ValueError):
            ssd_probe.assess(data,2)

    def test_stale_probe(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'probe'
            self.assertFalse(w.ssd_checks(p)['قراءة SMART'])
            p.write_text(json.dumps(dict.fromkeys(w.smart_labels,True)))
            self.assertTrue(all(w.ssd_checks(p).values()))
            os.utime(p,(1,1))
            self.assertFalse(w.ssd_checks(p)['قراءة SMART'])

    def test_review(self):
        import runpy,sys
        from unittest.mock import Mock
        vault=Mock()
        with patch.dict(sys.modules,{'aura_vault':vault}),patch.object(sys,'path',sys.path.copy()):
            runpy.run_path(str(Path(__file__).with_name('review_cloud.py')),run_name='__main__')
        calls=vault.rest.call_args_list
        self.assertEqual(calls[0].args,('cloud','check'))
        self.assertEqual(calls[1].args[:3],('cloud','forget','--dry-run'))

    def test_probe_requires_identification(self):
        import ssd_probe
        from types import SimpleNamespace
        def smart(args, **kwargs):
            self.assertEqual(args[-1], '/dev/sda')
            self.assertIn('-i', args)
            data = dict(model_name='CT480BX500SSD1',smart_status={'passed':True},
                        ata_smart_attributes={'table':[dict(id=i,raw={'value':v})
                            for i,v in [(5,0),(187,0),(197,0),(198,0),(194,25)]]})
            return SimpleNamespace(stdout=json.dumps(data),returncode=0)
        with patch('subprocess.check_output', side_effect=['/dev/sda3','sda']), patch('subprocess.run',smart):
            self.assertTrue(all(ssd_probe.probe().values()))
        for data in [{},{'model_name':'WDC'}]:
            with self.assertRaisesRegex(ValueError,'model'):
                ssd_probe.assess(data,0)

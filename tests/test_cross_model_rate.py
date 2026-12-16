from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.cross_model_checkpoint import HOME,verify
from research.cross_model_rate import allowance,digest,meter,read
from research.cross_model_resource_rows import analyze
from research.cross_model_v1.episode import save
from research.cross_model_v1.transport import MODELS

ROOT=HOME/'paired-study'


class RateTests(unittest.TestCase):
    def test_no_retry_or_fabricated_receipt(self):
        with TemporaryDirectory() as t:
            root=Path(t)
            run=root/'qwen-01'
            run.mkdir()
            body=dict(model=MODELS['qwen'],messages=[],max_tokens=7000)
            save(run/'api-01.json',dict(response=dict(usage=dict(prompt_tokens=20,completion_tokens=2,total_tokens=22))))
            save(run/'api-02.json',dict(request=body,started=45))
            reserve=allowance(body)
            notice=dict(request=digest(body),index=2,status=429,started=45,reserve=reserve)
            for missing in ({},dict(index=1),dict(status=403),dict(started=46),dict(reserve={}),dict(request='bad')):
                with self.subTest(case=missing),self.assertRaises(ValueError):
                    meter(root,'qwen',{run.name:dict(notice,**missing)} if missing else {})
            costs=meter(root,'qwen',{run.name:notice})
            self.assertEqual(costs['tokens'],22+reserve['tokens'])
            self.assertEqual(costs['pending_costs'],1)
            self.assertEqual(costs['requests'],1)
            self.assertNotIn('response',read(run/'api-02.json'))

    def test_real_limit(self):
        v=verify(ROOT,11)
        k=list(v['results'])[-1]
        stop=read(ROOT/'interruptions'/(k+'.json'))
        self.assertEqual(len(stop['requests']),3)
        self.assertEqual(stop['refused']['index'],4)
        self.assertIsNone(stop['refused']['usage'])
        self.assertFalse(stop['trace'][-1]['observation_delivered'])
        self.assertEqual(v['results'][k]['usage']['tokens'],6291)
        self.assertIsNone(v['results'][k]['reward'])

    def test_work_aggregation(self):
        v=read(ROOT/'work-0011.json')
        self.assertEqual(analyze(v,11),v['summary'])
        self.assertEqual(v['summary']['primary']['simulation'],170)
        self.assertEqual(v['summary']['primary']['simulation_timed'],23)
        v['rows'][0]['grades']['terminal']['compile_timed']=7
        with self.assertRaises(ValueError):
            analyze(v,11)


class CompileAudit(unittest.TestCase):
    def test_only_candidate(self):
        from research.cross_model_compile_review import banner
        ok=' Version V_Full64 -- date\nError-[ICPD] Conflict\n candidate.sv, 25\n'
        self.assertEqual(banner(ok,'V'),1)
        for bad in [ok+ok,ok.replace('candidate.sv','checker.sv'),ok.replace('V_Full64','other'),
                    ok+'Error-[OTHER] Unknown\n', 'Version V -- date\n']:
            with self.assertRaises(ValueError):
                banner(bad,'V')

    def test_seal_and_role(self):
        from research.cross_model_v1.episode import sha
        import research.cross_model_compile_review as cr
        r=read(ROOT/'compile-review.json')
        self.assertEqual(r['adapter'],sha(cr.__file__))
        trial=r['trial']+'.json'
        account=read(ROOT/'accounting'/trial)
        self.assertEqual(account['seal'],r['seal'])
        self.assertEqual(account['grades']['public-04']['digest'],r['public_grade'])
        self.assertEqual(account['grades']['terminal']['digest'],r['terminal'])
        row=read(ROOT/'training'/trial)
        self.assertEqual(row['public']['public-04']['source_sha256'],r['source'])
        self.assertEqual(row['public']['public-04']['category'],'compile_error')
        self.assertEqual(row['audit']['category'],'transaction_functional_error')

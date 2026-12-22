import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_iv6.coverage import digest
from research.phase_v import (channel_change, channel_report, diagnostic, public_probe,
                              search_entry, stereo_data, symbolic, symbolic_audit, symbolic_replay)
from research.phase_v.stereo_entry import DATA
from task_families.framed_capture import boundary_search as design


class ArchivedReceivers(unittest.TestCase):
    def setUp(self):
        self.prefix = Path(os.environ['PB_IV']) if 'PB_IV' in os.environ else None

    def test_programs(self):
        jobs = design.objects()
        words = list(design.programs())
        self.assertEqual(len(set(words)),462)
        self.assertEqual([j.solutions() for j in jobs],[((1,7,7,1),),((0,16,8),),((0,15,8),)])
        for j in jobs:
            for text in ('[true,7,7,1]','[1,7,7,1.0]','[1,0,1]','[0,16,9]','{}','[]','not JSON'):
                self.assertIsNone(design.evaluate(j,text)[0])
            for other in jobs:
                self.assertEqual(design.evaluate(j,json.dumps(other.solutions()[0]))[0],int(j==other))
        for word in words:
            self.assertEqual(len(list(design.pins(word))),len(design.stream(word)))
        self.assertEqual(design.evaluate(jobs[0],'[1,7,7,6]'),(0,'nonminimal'))

    def test_implementations(self):
        search_entry.BANK.audit(self.prefix,replay=True)
        tested = channel_report.rows('search-open')
        self.assertEqual(len(tested),30)
        for x in tested:
            self.assertEqual(x['hits'],{'owner':33,'count':5,None:0}[x['fault']])
        self.assertEqual(len({x['signature'] for x in tested}),3)

    def test_real_vs_policy(self):
        old = channel_report.rows('transfer')
        self.assertEqual(len({x['source'] for x in old}),10)
        self.assertEqual(len({x['fault_profile'] for x in old}),2)
        for r in old:
            self.assertFalse(any(r['optimal_hits'].values()))
            self.assertTrue(r['before'] and not r['after'] and not r['regressed'])
        self.assertEqual([r['structure'].get('LATCHES') for r in channel_report.synthesis()],
                         ['2',None,'2',None,'0','0','1'])

    def test_shortest(self):
        x = next(x for x in symbolic.panel() if x.key==channel_change.TRIAL)
        words = ['100000']+['011000']*7+['010000']*7+['011000']
        self.assertEqual(symbolic_replay.check(x,words,self.prefix)['index'],15)
        tag,cases,depth,size,reg = next(symbolic_audit.plans())
        record = channel_report.rows('comparisons/calls')[0]['calls'][0]
        record['script'] = 'wrong'
        with self.assertRaises(ValueError):
            list(symbolic_audit.validate_batch(iter([record]),cases[:size],depth,reg))

    def test_search_first(self):
        entry = next(iter(diagnostic.register(search=True).values()))
        cfg,job = entry[1]['config'],entry[-1]
        def exchange(step,body,timeout):
            if step==1:
                return public_probe.scripted(step,[('read',dict(file='spec.md')),
                    ('read',dict(file='stimulus.json')),
                    ('edit',dict(file='stimulus.json',content=job.source('debug'))),('test',{})])
            self.assertNotIn('wrong_fault_set',body['messages'][-1]['content'])
            return public_probe.scripted(step,[('edit',dict(file='stimulus.json',
                content=json.dumps(job.solutions()[0]))),('submit',{})])
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'run'
            r = diagnostic.interact(cfg,out,exchange,self.prefix,panel='search')
            self.assertEqual(r['reward'],1)
            check = diagnostic.first_score(cfg,out,self.prefix,search=True,expected=r['evidence'])
            self.assertEqual(check['first']['terminal']['reward'],0)
            (out/'input'/'stimulus.json').write_text('[1,7,7,1]')
            with self.assertRaises(ValueError):
                diagnostic.audit(cfg,out,self.prefix,search=True,expected=r['evidence'])

    def test_exposure(self):
        if 'PB_CODEC' not in os.environ:
            self.skipTest('requires pinned tokenizer')
        batch = stereo_data.fault_examples(Path(os.environ['PB_CODEC']),self.prefix)
        stereo_data.authorize(batch,True)
        batch[0]['partition'] = 'train'
        with self.assertRaises(ValueError):
            stereo_data.authorize(batch,True)

    def test_table_inventory(self):
        report, = channel_report.rows('accounting')
        self.assertEqual(report['tables'],{p.relative_to(DATA).as_posix():digest(p)
                         for p in DATA.rglob('*.jsonl') if p.name!='accounting.jsonl'})
        self.assertEqual(report['catalogue_control'],dict(calibration=[2,4,6,8],search=[2,4,6,6]))
        self.assertEqual(report['replay']['success'],307)
        self.assertEqual(report['industry']['trial_bound'],441)

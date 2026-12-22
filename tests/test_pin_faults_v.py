import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import boundary_release as review, escape_entry as escape, pin_faults, snapshots


class PinReview(unittest.TestCase):
    def test_bit_sweep(self):
        seen = set()
        for _,device in pin_faults.devices():
            width = sum(w for w,_ in device.outputs)
            scans = list(pin_faults.masks(width,13))
            self.assertEqual(scans[0],('clean',[0]*13))
            for cycle in range(13):
                self.assertEqual({bits[cycle] for name,bits in scans if name=='single'},
                                 {1<<i for i in range(width)})
            self.assertEqual([x.bit_count() for x in scans[-2][1]],[2,0]*6+[2])
            seen.add(device.name)
        self.assertEqual(len(seen),62)
        labels = [('clean',0,0),('double',1,3),('single',2,1)]
        self.assertEqual(pin_faults.describe(labels,'10x')['errors'],
                         {'clean_false_alarm':1,'double_miss':1,'single_unknown':1})

    def test_paired_controls(self):
        rows = list(escape.BANK.catalog())
        self.assertEqual(len({r['key'] for r,_,_ in rows}),66)
        for (_,a,x),(_,b,y) in zip(rows[::2],rows[1::2],strict=True):
            self.assertEqual(a['initial'],b['initial'])
            self.assertEqual(x.spec().replace('Qualify checker A','Qualify checker B',1),y.spec())
            self.assertNotEqual(x.answer(),y.answer())
        escape.BANK.audit()
        meta,_,_ = next(escape.jobs())
        receipt = next(iter(escape.evidence('industrial')))
        with self.assertRaises(ValueError):
            escape.compare(meta,dict(receipt,trial='other'))

    def test_workspace(self):
        _,slot,job = next(escape.BANK.catalog())
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/'public'
            _,_,grade,_ = escape.BANK.bind(slot,dest)
            self.assertEqual({p.name for p in dest.iterdir()},{'stimulus.json','spec.md'})
            path = dest/'stimulus.json'
            self.assertIsNone(grade.evaluate(path,'terminal')['reward'])
            for raw in [json.dumps(dict(job.answer(),bit=False)), '{"cycle":4,"cycle":3}',
                        'null','[]','{}','é','0'*513]:
                with self.assertRaises(ValueError):
                    escape.design.parse(job,raw.encode())
            self.assertEqual(escape.design.parse(job,json.dumps(job.answer()).encode()),job.answer())

    def test_non_destructive_overlay(self):
        old,_ = snapshots.CLOCKED.validate()
        new,stats = snapshots.BOUNDARIES.validate()
        self.assertEqual(new['review_of'],snapshots.CLOCKED.current)
        self.assertEqual(old['files']['current_scores'],new['files']['current_scores'])
        self.assertEqual(len(set(new['conflicts'])-set(old['conflicts'])),6)
        self.assertEqual(old['current']['success']-new['current']['success'],6)
        self.assertEqual(new['current']['success'],stats['overall']['success'])
        self.assertEqual(old['new_views']['outside_panels'],new['new_views']['outside_panels'])
        self.assertEqual(new['new_views']['positive_for_review']['records'],1438)
        bad = [r for r in review.records('combined') if r['status']=='counterexample']
        self.assertEqual({r['trial'] for r in bad},set(new['changes']))
        self.assertEqual({r['role'] for r in bad},{'development'})
        self.assertEqual(sum(r['observer'] for r in bad),3)

    def test_repair_panel(self):
        from research.phase_v import consume
        rows = list(consume.authenticated(review.DATA/'repairs.jsonl',
            '8699183177d26e1e9ea38ad488c26d8d7e81ed0a99e4f8689ab21e8e00e66a0b'))
        self.assertEqual({r['trial'] for r in rows},set(review.gate.CASES+review.gate.MORE))
        for r in rows:
            self.assertEqual(r['controls']['original']['source'],r['starter'])
            for key,score in r['controls'].items():
                self.assertEqual(score['reward'],int(key!='original'))
                self.assertEqual(score['checks']['terminal'],'pass')
                self.assertEqual(score['checks']['heldout'],'pass')

    def test_strict_score_type(self):
        from research.phase_v import comparison,suite
        items = suite.roster(True)
        rows = [dict(trial=s['trial'],config=i['config'],submitted=True,reward=1,
                     provider='test',model='local') for i,s in suite.schedule(items)]
        for override in (dict(reward=True),dict(reward=False),dict(reward=1.0),dict(submitted=1)):
            with self.assertRaises(ValueError):
                comparison.summarize([dict(rows[0],**override)]+rows[1:],items)

    def test_single_view(self):
        from research.phase_v import escape_compact
        job = next(escape.design.objects())
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/'task'
            escape_compact.start(job.name,root)
            spec = (root/'spec.md').read_text()
            self.assertTrue(spec.endswith(job.codes[job.side]))
            self.assertNotIn(job.codes[1-job.side],spec)
            self.assertEqual((root/'stimulus.json').read_text(),job.source())

    def test_complementary_challenges(self):
        from research.phase_v import consume,pin_report
        rows = list(consume.authenticated(review.DATA/'overlap.jsonl',
            '6c5d268834d0bbc36fb157ebe864eaeb637865a33089aa19e5007c022b7ac453'))
        traces = {r['trial'] for r in consume.authenticated(review.DATA/'traces.jsonl',
            review.gate.input_edges.TRACES) if r.get('current')==0 and 'errors' in r}
        missed = {r['trial'] for r in rows if r.get('current')==0 and r['previous']=='pass'}
        self.assertEqual({r['trial'] for r in pin_report.reduced()},missed)
        self.assertEqual(len(missed),10)
        self.assertEqual(len(traces),713)
        seen = {r['trial'] for r in rows if r['status']=='counterexample'}
        self.assertLessEqual(missed,seen)
        self.assertEqual(sum(r.get('previous')=='counterexample' and r['status']=='pass' for r in rows),3)

import os
import unittest
from pathlib import Path
from research.phase_v import sensor,transfer,portable


class SensorTests(unittest.TestCase):
    def test_domain(self):
        items = list(transfer.manifest())
        self.assertEqual(len({x['problem'] for x,p in items}),12)
        for meta,p in items:
            old = p.source(meta['relation'])
            outcome = portable.compare(p,old,p.source('alternate'))
            self.assertEqual(outcome['fraction'],1)
            self.assertTrue(outcome['fixed'])
            self.assertFalse(outcome['regressed'])
            unqualified = meta['relation']=='unqualified'
            masked = outcome['boundaries']['disabled']['before']
            self.assertEqual(masked,len(outcome['fixed']) if unqualified else 0)
            self.assertFalse(outcome['boundaries']['reset']['before'])
            if not unqualified:
                kind = 'opposite' if p.family==sensor.design.ENCODER else 'threshold'
                self.assertEqual(outcome['boundaries'][kind]['before'],len(outcome['fixed']))

    def test_collision_transfers_to_family(self):
        fields = 'problem initial input prompt normalized target text_label label behavior'.split()
        rows = [dict({k:str(i) for k in fields},trial=str(i),length=42,joint='g',
                     partition='train',parents=[],source='q',template='t',messages=['sample'])
                for i in range(2)]
        protected = [dict(rows[0],partition='diagnostic',source='p',template='e',joint='d')]
        ids = [dict(r,eligibility=True,panel_collision=False,study_role='development') for r in rows]
        self.assertEqual(transfer.shortlist(rows,[],protected,ids),[])
        self.assertEqual(len(transfer.shortlist(rows,[],[],ids)),2)
        ids[0]['label']='wrong'
        with self.assertRaises(ValueError):
            transfer.shortlist(rows,[],[],ids)

    @unittest.skipUnless(os.getenv('PB_IV'),'Icarus required')
    def test_pin_controls(self):
        rows = list(sensor.run(Path(os.environ['PB_IV'])))
        self.assertEqual(len(rows),24)
        self.assertEqual(sum(r['status']=='pass' for r in rows),12)

    def test_industrial_panels(self):
        from research.phase_v.sensor_entry import SENSOR
        from research.phase_iv6.coverage import read
        from research.phase_iii.challenges import observation
        base = Path('experiments/phase-v')
        slots = list(SENSOR.catalog())
        self.assertEqual(len({i['config'] for i,s,p in slots}),12)
        failed = {r['trial']:r for r in read(base/'withdraw3093.jsonl')
                  if r['reward']==1 and r['status']=='counterexample'}
        pairs = set()
        for r in read(base/'probe-withdraw-vcs.jsonl'):
            t = r['trial']
            self.assertEqual(r['delivery'],failed[t]['source'])
            self.assertEqual(r['compile_exit'],0)
            self.assertEqual(r['run_exit'],0)
            self.assertEqual(observation(r),observation(r['opened']))
            mode = r['control'].removeprefix(t+'-')
            if mode=='probe':
                self.assertEqual(observation(r),observation(failed[t]))
            else:
                self.assertEqual(r['status'],'pass')
            pairs.add((t,mode))
        self.assertEqual(pairs,{(t,m) for t in failed for m in ('probe','terminal')})

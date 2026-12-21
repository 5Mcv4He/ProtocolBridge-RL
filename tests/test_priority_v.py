import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_iv6.coverage import read
from research.phase_v import revision,capture_review,raster,industrial,catalog

BASE = Path('experiments/phase-v/development')


def delivery(batch,trial):
    d, = [r for r in read(BASE/batch/'records.jsonl') if r['slot']['trial']==trial]
    return d


class ConflictTests(unittest.TestCase):
    def test_sealed_interactions(self):
        for n in (16,116,135,154):
            t = f'media-round2-{n:03}'
            d = delivery(f'media-round2-from{n//12*12:03}',t)
            self.assertEqual(d['audit']['reward'],0)
            self.assertEqual(capture_review.evidence(d['slot'],d['submission'])['trial'],t)
            with self.assertRaises(ValueError):
                capture_review.evidence(d['slot'],d['submission']+' ')

    def test_directed_events(self):
        revision.gate()
        self.assertEqual({p.name for p,m in raster.jobs()},revision.OBJECTS)
        self.assertEqual(len(revision.OBJECTS),32)

    def test_regrade_is_append_only(self):
        x = dict(trial='a',source='bytes',task='task',reward=1,repair=True)
        y = dict(x,status='counterexample')
        new = revision.rerate(x,y)
        self.assertEqual((x['reward'],new['reward'],new['repair']),(1,0,False))
        with self.assertRaises(ValueError):
            revision.rerate(x,dict(y,source='other'))
        self.assertEqual(revision.rerate(dict(x,reward=0),dict(y,reward=0,status='pass'))['reward'],0)

    def test_industry(self):
        records = [x for x in industrial.meter() if x['bank']=='priority-vcs']
        self.assertEqual(len({r['trial'] for r in records}),7)
        self.assertEqual(len(records),14)

    @unittest.skipUnless(os.getenv('PB_IV'),'Set PB_IV to an Icarus prefix')
    def test_real_false_positive(self):
        d = delivery('media-round1-from052','media-round1-055')
        self.assertEqual(d['audit']['reward'],1)
        s = d['slot']
        row, = [r for r in catalog.select('comprehensive',task=s['task'])
                if r['initial']==s['initial'] and r['bank']=='media']
        with TemporaryDirectory() as td:
            src = Path(td)/'target.sv'
            src.write_bytes(d['submission'].encode())
            result = catalog.operate(row,Path(td)/'trial',src,Path(os.environ['PB_IV']))
            self.assertEqual(result['original_reward'],1)
            self.assertEqual(result['reward'],0)

import json
from itertools import product
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import stream_gate as gate,stream_audit as audit,stream_product as export
from task_families.stream_ownership import probes,score,design


class TestStreams(unittest.TestCase):
    def test_same_inputs_different_obligations(self):
        for group in audit.cohorts():
            self.assertEqual(len(audit.conflicts(group)),3)
            for k in ('design','scaffold','shared','rewrite','compound'):
                self.assertEqual(len({p.source(k) for p in group}),1)
            for p in group:
                self.assertNotEqual(p.source('shared'),p.source('rewrite'))
                self.assertTrue(score.material(p,'terminal')[1].startswith(
                    '\n'.join(score.common_rows(p))+'\n'))

    def test_debts(self):
        seq = [score.reset(),(0,1,3,3,0),(0,1,2,1,1),(0,1,1,2,2),(0,0,0,0,3)]
        for rule,end in [('atomic',[(0,0,0),(0,0,0),(0,3,3)]),
                         ('elastic',[(0,1,3),(1,2,3),(0,1,2)]),
                         ('fenced',[(0,1,3),(0,2,3),(0,0,0)])]:
            p = design.Stream(design.FORK,rule,False)
            self.assertEqual(list(score.predict(p,seq))[2:],end)

    def test_owner_gaps_tail_reset(self):
        p = design.Stream(design.JOIN,'rotate',False)
        seq = [score.reset(),(0,3,2,1,1),(0,2,2,2,1),(0,3,3,1,0),(0,3,3,1,1),
               (0,3,0,2,1),(1,3,3,3,1),(0,3,3,2,1)]
        self.assertEqual(list(score.predict(p,seq)),[(0,0,0),(1,1,0),(0,0,0),(0,0,0),
                                                    (1,1,1),(2,1,0),(0,0,0),(1,0,1)])

    def test_controls_and_erasure(self):
        for job in probes.objects():
            seq,_ = probes.shortest(job.family,job.distance)
            y = probes.signatures(job.family,seq)
            for i in range(len(seq)):
                deleted = {tuple(row[:i]+row[i+1:]) for row in y}
                if job.distance==2:
                    self.assertEqual(len(deleted),4)
            for _,rows,labels,reward in gate.controls(job):
                raw = json.dumps([rows,labels]).encode()
                if reward is None:
                    with self.assertRaises(ValueError):
                        probes.parse(job,raw)
                else:
                    args = probes.parse(job,raw)
                    self.assertEqual(all(probes.classify(job,*args).values()),bool(reward))

    def test_transfer_of_compressed_model(self):
        for job in probes.objects():
            if job.distance==2:
                continue
            for seq in gate.transitions(job.family):
                for p,expected in zip(job.profiles,probes.signatures(job.family,seq)[:3],strict=True):
                    outputs = score.predict(p,seq)
                    actual = [4*x+y if p.family==design.FORK else x for x,y,_ in outputs]
                    self.assertEqual(actual,expected)

    def test_shorter_sequences(self):
        # Every 2-clock fixture sequence is insufficient for either device.
        for family in design.RULES:
            for seq in product(probes.alphabet(family),repeat=2):
                y = probes.signatures(family,seq)
                self.assertLess(len(set(map(tuple,y))),4)

    def test_frozen_inputs(self):
        rows = [m for m,_,_ in export.tasks()]
        self.assertEqual(len(set(r['problem'] for r in rows)),76)
        self.assertEqual(len(set(r['initial'] for r in rows)),33)

    @unittest.skipUnless(os.environ.get('PB_IV'),'requires simulator')
    def test_live_grading_and_tampering(self):
        prefix = Path(os.environ['PB_IV'])
        self.assertEqual(len(list(gate.check(prefix))),24)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'stimulus.json'
            job = next(probes.objects())
            _,seq,y,_ = next(gate.controls(job))
            path.write_text(json.dumps([seq,y]))
            grade = gate.Grade(job,prefix)
            out = path.parent/'terminal'
            result = grade.grade(path,out,'terminal')
            self.assertEqual(result['reward'],1)
            grade.replay(out,'terminal',result['source_sha256'])
            (out/'stimulus.json').write_text('[]')
            with self.assertRaises(ValueError):
                grade.replay(out,'terminal',result['source_sha256'])


if __name__=='__main__':
    unittest.main()

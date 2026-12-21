from copy import deepcopy
from unittest import TestCase

from research.phase_iv6 import earlier, earlier_check, pinned
from research.phase_iv6.coverage import ROOT, digest, read
from argparse import Namespace


class EarlyBridge(TestCase):
    def test_denominator(self):
        args = Namespace()
        pinned.release(args)
        root,seal = args.earlier
        self.assertEqual(digest(root/'index.jsonl'),seal)
        self.assertEqual(digest(root/'plan.jsonl'),earlier_check.FRAME)
        plans = list(read(root/'plan.jsonl'))
        self.assertEqual(len({r['signature'] for r in plans}),976)
        prior = [t for row in plans for t in row['earlier_trials']]
        self.assertEqual(len(prior),len(set(prior)))
        self.assertEqual(len(prior),1515+288+30)
        self.assertEqual(sum(r['needed'] for r in plans),1288)
        self.assertEqual(sum(r['runtime']=='sdk' for r in plans),12)
        self.assertTrue(all(r['needed']==max(0,3-len(r['earlier_trials'])) for r in plans))

    def test_strict_compatibility(self):
        case = next(read(ROOT/'earlier/origins46-pilot/records.jsonl'))
        s = dict(case['slot'],file=case['task']['deliverable'],runtime='direct')
        original = earlier.signature(s)
        for k in earlier.FIELDS:
            with self.subTest(field=k):
                self.assertNotEqual(original,earlier.signature(dict(s,**{k:'changed'})))
        self.assertEqual(original,earlier.signature(dict(s,trial='other')))

    def test_meter(self):
        from research.phase_iii.executor_study import checked
        d = next(x for x in read(ROOT/'earlier/origins46-pilot/records.jsonl')
                 if x['slot'].get('executor')=='sdk')
        meter = deepcopy(d['meter'])
        checked(d,meter)
        meter['dispatches'].pop()
        with self.assertRaises(ValueError):
            checked(d,meter)

    def test_industrial(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from research.phase_iv6.followup_checks import observation, PANELS, validate
        for name,(_,pin) in PANELS.items():
            path = ROOT/name/'industrial.jsonl'
            jobs = list(validate(path,pin))
            self.assertEqual(len(jobs),23 if name=='continuation' else 28)
            self.assertEqual(sum(observation(z)!=z['opened'] for z in jobs),int(name=='continuation'))
            with TemporaryDirectory() as tmp:
                f = Path(tmp)/path.name
                f.write_bytes(path.read_bytes()+b' ')
                with self.assertRaises(ValueError):
                    list(validate(f,pin))

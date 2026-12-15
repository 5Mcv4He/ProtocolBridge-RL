import unittest
from unittest.mock import patch

from scripts.legacy_capsule_pins_v1 import PAIRS, render, observe
from task_families.probe_reduction_v1 import task, exhaust


class Challenge(unittest.TestCase):
    def test_pin_source_and_scope(self):
        plan = task.read(task.HOME/'transfer-pin2-plan.json')
        self.assertEqual(plan['objects'].keys(),PAIRS.keys())
        for key,row in plan['objects'].items():
            bench = render(row['spec'])
            self.assertEqual(row['manifest'], PAIRS[key])
            self.assertIn('offered=0; completed=0;',bench)
            self.assertEqual(task.sha256(bench.encode()).hexdigest(),row['bench'])
            with self.assertRaises(ValueError):
                observe(row['spec'],'PB_DONE x x x',)
        invalid = task.read(task.HOME/'pins-stopped.json')
        self.assertIsNone(invalid['reward'])
        self.assertTrue(invalid['counts_unknown'])

    def test_monotonicity_is_measured(self):
        # Passing masks 1 and 7. Adding row two or three loses isolation.
        r = exhaust.summarize([[0],[1],[2]],[1,0,0,0,0,0,1])
        self.assertEqual(r['minimum_masks'],[1])
        self.assertEqual(r['add_one_losses'],2)
        with self.assertRaises(ValueError):
            exhaust.summarize([[0],[1]],[1,0,0])

    def test_provenance_and_minima(self):
        plans = task.read(task.PLAN)
        self.assertEqual(plans,exhaust.design())
        self.assertEqual(task.plan(),task.read(task.GATE))
        self.assertEqual(len(plans['jobs']),11)
        self.assertEqual({r['expected']['minimum'] for r in plans['jobs'].values()},{1,2,3})
        self.assertEqual(len(task.select()),4)
        for eid in task.select():
            z, _, _, _, _, seq = task.parent(eid)
            c = z['contract']
            with patch.object(task.feedback,'ShortJob'), patch('task_families.diagnostics_v1.bank.Transport'):
                g = task.Trim(z,seq,'unused',0)
            outcomes = task.cases(eid)
            self.assertEqual([y for _,_,y in outcomes],[0,0,1,None])
            for name,raw,y in outcomes:
                self.assertEqual(g.rejection(raw,'terminal') is None,y is not None)
                if y is not None:
                    for role in ('public','terminal','heldout'):
                        with patch.object(task.Grader,'verify',return_value={'reward':int(name!='miss')}):
                            verdict = g.verify(None,task.parse(c,raw),role)
                        self.assertEqual(verdict['reward'],1 if name=='long' and role=='heldout' else y)

    def test_all_or_nothing(self):
        z,_,_,_,_,seq = task.parent('av3-e-09')
        c = z['contract']
        lines=[]
        for mask,rows in exhaust.subsequences(seq):
            lines.append(f'PB_MASK {mask}')
            traces = [exhaust.predict(c,rows,k) for k in exhaust.LEGAL+exhaust.controls(c)]
            for i,row in enumerate(zip(*traces)):
                lines.extend(f'PB_OBS {i} {j} {n:09x}' for j,n in enumerate(row))
            lines.append(f'PB_DONE {len(rows)} {len(traces)}')
        log = '\n'.join(lines)
        self.assertEqual(exhaust.analyze(c,seq,log)[0]['minimum'],1)
        for data in (log[:-3],log.replace('PB_MASK 1\n','PB_MASK 2\n'),log+'\nFatal'):
            with self.assertRaises(ValueError):
                exhaust.analyze(c,seq,data)

from copy import deepcopy
from pathlib import Path
import json
import unittest

from research.phase_iii import receiver, observe, named, cells, router, design
from task_families.sampled_cell import controls, verify, generate


class Evidence(unittest.TestCase):
    def test_consume(self):
        self.assertEqual(receiver.controls_check(),72)
        r = receiver.review(receiver.ROOT/'cells',list(receiver.assignment()))
        self.assertEqual(receiver.summary(r)['outcomes'],
                         dict(transition_mismatch=14,invalid_submission=3,agent_incomplete=1))
        self.assertEqual((r[2]['start_errors'],r[2]['corrected'],r[2]['introduced']),(1,1,10))

    def test_treatment(self):
        starts = list(receiver.assignment())
        for create in (cells.pair,named.allocation):
            plan = list(create(starts))
            self.assertEqual(len(plan),36)
            self.assertEqual(sum(z['arm']=='A' for z in plan[::2]),9)
            for left,right in zip(plan[::2],plan[1::2]):
                for k in ('kind','task','origin','limits','bank'):
                    self.assertEqual(left[k],right[k])
                self.assertNotEqual(left['arm'],right['arm'])

    def test_reencoding(self):
        tables = set()
        for k in generate.RULES:
            c = generate.Cell(k)
            tables.add(tuple(c.truth(row) for row in c.rows()))
            for case,raw in controls.examples(c):
                alt = named.encode(c,raw)
                self.assertEqual(verify.parse(c,named.translate(c,alt)), verify.parse(c,raw))
                self.assertEqual(named.independent(c,alt),cells.failures(c,raw.decode()))
                if case in ('reference','disjoint'):
                    with self.assertRaises(ValueError):
                        observe.mismatch(c,raw)
                else:
                    witness = observe.mismatch(c,raw)
                    self.assertEqual(set(witness),{'pins','active_terms'})
                    key = ''.join(str(witness['pins'][p]) for p in c.pins)
                    self.assertEqual(min(named.independent(c,alt)),key)
        self.assertEqual(len(tables),6)

    def test_invalid_inputs(self):
        c = generate.Cell('rise')
        for raw in (b'[]',b'null',b'[1]',b'[["x"]]',b'[""]',b'["1"*7]',b'["-------"];',
                    b'["---X---"]',b'["------"]',b' '*512+b'["-------"]',b'\xff'):
            self.assertIsNone(verify.parse(c,raw))
        for raw in (b'["launch !launch"]',b'["* slow"]',b'["pending"]',b'["!"]',
                    b'["!slow slow"]',b'["late  arm"]',b'["LATE"]',b'["a;"]'):
            self.assertIsNone(named.translate(c,raw))

    def test_generated_balance(self):
        slots = design.allocation()
        self.assertEqual(len(slots),18)
        for j in range(6):
            self.assertEqual(sorted(z['limits']['tests'] for z in slots[j::6]),[2,4,6])
        self.assertEqual(len({z['condition'] for z in slots}),6)

    def test_historical(self):
        rows = json.loads((receiver.ROOT/'cancel_aw.json').read_bytes())
        self.assertEqual(len(router.review(rows,'cancel_aw')),5)
        fake = deepcopy(rows)
        fake[0]['vcs_result']['check']='unrelated'
        with self.assertRaises(ValueError):
            router.review(fake,'cancel_aw')
        with self.assertRaises(ValueError):
            router.review(rows[1:]+rows[1:2],'cancel_aw')

    def test_public_observation_comparison(self):
        from research.phase_iii.contrast import read_pairs, paired
        rows = read_pairs(receiver.ROOT/'pairs')
        self.assertEqual(paired(rows),dict(paired_valid=14,fewer_remaining=9,more_remaining=5,
                                          fewer_introduced=10,more_introduced=4))
        self.assertEqual(sum(r['hints'] for r in rows),55)
        data = json.loads((receiver.ROOT/'pairs/pair-00-1.json').read_bytes())
        first = next(e['observation'] for e in data['trace'] if observe.CELL in e['observation'])
        first[observe.CELL]['pins']['launch'] ^= 1
        with self.assertRaises(ValueError):
            cells.analyze(data)

    def test_named_input_study(self):
        from research.phase_iii.contrast import read_pairs, paired
        rows = read_pairs(receiver.ROOT/'encoding',True)
        self.assertEqual(paired(rows),dict(paired_valid=16,fewer_remaining=12,more_remaining=3,
                                          fewer_introduced=12,more_introduced=2))
        self.assertEqual([receiver.summary([r for r in rows if r['arm']==a])['tokens']
                          for a in 'AN'],[397391,417398])

    def test_reverse_schedule(self):
        rows = json.loads((receiver.ROOT/'cancel_w.json').read_bytes())
        router.review(rows,'cancel_w')
        baseline = json.loads((receiver.ROOT/'single-direction.json').read_bytes())
        same = {(r['task'],r['case']):r for r in rows if r['case'] in router.MUTATIONS}
        self.assertEqual(len(baseline),30)
        for r in baseline:
            new = same.pop((r['task'],r['case']))
            self.assertEqual((r['source'],r['spec']),(new['source'],new['spec']))
            self.assertEqual(r['want'],new['icarus']['check'])
            self.assertEqual(r['mode'],'cancel_aw')
            if r['case'] in ('retain_w','wait_drift'):
                self.assertEqual(r['check'],'progress' if r['case']=='retain_w' else 'offset')
            else:
                self.assertEqual(r['status'],'pass')
        self.assertFalse(same)

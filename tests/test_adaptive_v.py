from collections import Counter, defaultdict
from itertools import combinations
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research.phase_v import adaptive_data as data, adaptive_probe, diagnostic as lab
from research.phase_v.adaptive_entry import BANK, DATA, gate, read
from task_families.production_test import adaptive, branch_score, design, memory, retention


class Adaptive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = list(BANK.catalog())
        cls.jobs = list(adaptive.objects())
        cls.prefix = Path(os.environ['PB_IV']) if 'PB_IV' in os.environ else None

    def test_exhaustive_lots_and_no_shared_solution(self):
        self.assertEqual(len(self.items), 32)
        self.assertEqual(len({p.name for _, _, p in self.items}), 16)
        self.assertEqual(len({s['initial'] for _, s, _ in self.items}), 9)
        self.assertEqual(len({s['condition'] for _, s, _ in self.items}), 32)
        chosen = []
        n = 0
        for a, b in adaptive.pairs():
            self.assertEqual(a.base, b.base)
            self.assertNotEqual(a.spec(), b.spec())
            for k in adaptive.STARTS:
                self.assertEqual(a.source(k), b.source(k))
            for fault in a.hypotheses:
                p = adaptive.Lot(a.base, fault)
                self.assertEqual(branch_score.minimum(p), p.optima()[0])
                n += 1
            if a in self.jobs:
                chosen.extend((a, b))
        self.assertEqual(n, 53)
        self.assertEqual(chosen, self.jobs)
        for a, b in combinations(self.jobs, 2):
            self.assertTrue(set(a.optima()[1]).isdisjoint(b.optima()[1]))

    def test_interaction_needed_not_just_early_return(self):
        costs = list(gate.report())
        self.assertEqual(len(costs), 24)
        self.assertEqual(sum(r['common_to_all'] for r in costs), 8)
        diffs = [r for r in costs if r['adaptive'] < r['stop_only']]
        self.assertEqual(Counter(r['family'] for r in diffs), {memory.NAME: 2, retention.NAME: 4})
        self.assertTrue(all(r['admitted_pair'] for r in diffs))
        self.assertEqual(max(r['stop_only'] - r['adaptive'] for r in diffs), 10)
        self.assertEqual(costs, list(read(DATA/'costs.jsonl')))

    def test_cannot_learn_from_future_observations(self):
        p = self.jobs[0]
        table = [('U1', 'UR')] * len(p.hypotheses)
        # First sweep writes only. Even if a later read distinguishes the
        # fault, branching right after U1 uses information not yet observed.
        for last in [('U1',), ('U1', 'DR')]:
            paths = p.parse(gate.encode(table[:-1] + [last]).encode())
            self.assertEqual(gate.classify(p, paths)['anticipating_pairs'], len(table)-1)
        self.assertEqual(gate.classify(p, table)['anticipating_pairs'], 0)

    def test_invalid_input_never_design_failure(self):
        p = self.jobs[-1]
        grade = gate.Grade(p)
        for ops in [[], ['I'], ['R'], ['UNKNOWN'], ['N']*(p.base.limit+1), [True], [[1]]]:
            with TemporaryDirectory() as td:
                f = Path(td)/'policy.json'
                f.write_text(gate.encode([ops]*len(p.weights)))
                self.assertIsNone(grade.evaluate(f, 'terminal')['reward'])

    def test_simulator_error_and_candidate_change(self):
        p = self.jobs[-1]
        grade = gate.Grade(p)
        with TemporaryDirectory() as td:
            path = Path(td)/'policy.json'
            path.write_text(gate.encode(gate.witness(p)))
            with patch.object(branch_score.verify, 'simulate', side_effect=RuntimeError('down')):
                with self.assertRaises(RuntimeError):
                    grade.evaluate(path, 'terminal')
            with patch.object(branch_score.verify, 'simulate', side_effect=lambda *_: path.write_text('[]')):
                with self.assertRaisesRegex(ValueError, 'Changed candidate'):
                    grade.evaluate(path, 'terminal')

    def test_causal_noncanonical_answer_and_replay(self):
        p = next(p for p in self.jobs if any(gate.classify(p, t)['work'] == gate.minimum(p)
                 and t != gate.witness(p) for t in gate.early_stop(p.base)))
        alt = next(t for t in gate.early_stop(p.base)
                   if gate.classify(p, t)['work'] == gate.minimum(p) and t != gate.witness(p))
        with TemporaryDirectory() as td:
            root = Path(td)
            g = gate.Grade(p, self.prefix)
            path = root/g.filename
            path.write_text(json.dumps(alt, indent=1))
            result = g.grade(path, root/'receipt', 'terminal')
            self.assertEqual(result['reward'], 1)
            self.assertEqual(g.replay(root/'receipt', 'terminal', result['source_sha256']), result)
            (root/'receipt'/g.filename).write_text(p.source('fixed'))
            with self.assertRaises(ValueError):
                g.replay(root/'receipt', 'terminal', result['source_sha256'])

    def test_logical_and_pin_controls(self):
        BANK.audit(self.prefix, replay=True)
        results = list(read(DATA/'controls.jsonl'))
        self.assertEqual(len(results), 128)
        self.assertEqual(Counter(x['reward'] for x in results), {1: 26, 0: 86, None: 16})

    def test_feedback_and_ignoring_mix(self):
        probe = list(read(DATA/'probes.jsonl'))
        self.assertEqual({r['config'] for r in probe}, set(lab.register(adaptive=True)))
        pairs = defaultdict(list)
        for r in probe:
            pairs[r['parent'], r['start']].append(r)
        self.assertEqual(len(pairs), 16)
        for a, b in pairs.values():
            self.assertEqual(a['uniform_source'], b['uniform_source'])
            self.assertEqual(a['candidates'], b['candidates'])
            self.assertNotEqual(a['selected'], b['selected'])
            self.assertEqual(a['feedback'][0], b['feedback'][0])
        self.assertEqual(sum(r['uniform'] for r in probe), 14)
        self.assertTrue(all(r['reward'] == r['heldout'] == 1 for r in probe))
        live = next(adaptive_probe.measure(self.prefix))
        self.assertEqual(live, probe[0])

    def test_recover_first_answer_before_public_selection(self):
        a, b = self.jobs[:2]
        cid = next(i['config'] for i, slot, p in self.items if p == a and slot['origin'] == 'fixed')
        edits = [gate.encode(gate.witness(p)) for p in (b, a)]

        def send(step, body, timeout):
            text = json.dumps(body)
            self.assertNotIn(a.name, text)
            self.assertNotIn('anticipating_pairs', text)
            self.assertNotIn('optimum_vectors', text)
            if step == 1:
                actions = [('read', dict(file=f)) for f in ('spec.md', 'policy.json')]
            elif step in (2, 3):
                actions = [('edit', dict(file='policy.json', content=edits[step-2])), ('test', {})]
            else:
                actions = [('submit', {})]
            return adaptive_probe.public_probe.scripted(step, actions)

        with TemporaryDirectory() as td:
            out = Path(td)/'session'
            result = lab.interact(cid, out, send, self.prefix, panel='adaptive')
            self.assertIsNone(result['tokens'])
            first = lab.first_score(cid, out, self.prefix, expected=result['evidence'], adaptive=True)
            self.assertEqual((first['first']['terminal']['reward'], first['final_reward']), (0, 1))
            self.assertFalse(first['prior_test'])
            (out/'input'/'policy.json').write_text('[]')
            with self.assertRaises(ValueError):
                lab.audit(cid, out, self.prefix, expected=result['evidence'], adaptive=True)

    @unittest.skipUnless('PB_CODEC' in os.environ, 'Provide the pinned tokenizer')
    def test_no_unreviewed_control_exports(self):
        rows = data.examples(Path(os.environ['PB_CODEC']), self.prefix)
        data.authorize(rows)
        self.assertEqual(len({r['label'] for r in rows}), 16)
        self.assertEqual(len({r['prompt'] for r in rows}), 32)
        self.assertTrue(all(len(r['parents']) == 2 and r['length'] <= 1024 for r in rows))
        for key in ('parents', 'partition', 'prompt', 'messages', 'behavior', 'label'):
            with self.assertRaises(ValueError):
                data.authorize([dict(rows[0], **{key: 'tamper'}), *rows[1:]])
        with self.assertRaises(ValueError):
            data.authorize(rows[1:])


if __name__ == '__main__':
    unittest.main()

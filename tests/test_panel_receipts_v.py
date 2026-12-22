"""No service calls: real controllers and historical responses, private temporary outputs."""
from collections import Counter
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import benchmark, comparison, consume, public_probe, reference, suite


@contextmanager
def replace(path, transform):
    before = path.read_bytes()
    try:
        value = json.loads(before)
        path.write_text(json.dumps(transform(value)))
        yield
    finally:
        path.write_bytes(before)


@unittest.skipUnless(os.getenv('PB_IV'), 'requires Icarus for historical sessions')
class PanelReceipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.prefix = Path(os.environ['PB_IV']) if 'PB_IV' in os.environ else None
        cls.items = [i for i in suite.roster(True) if i['key'] == 'pb03']
        cls.slots = dict((s['trial'], i) for i, s in suite.schedule(cls.items))
        cls.sessions = cls.root/'sessions'
        formal = suite.ROOT/'formal'
        # Read each selected trial from its individually sealed batch.
        for ref in consume.authenticated(formal/'formal.jsonl', reference.INDEX):
            folder = formal/ref['batch']
            if not any(s['trial'] in cls.slots for i, s in cls.cells[ref['batch']]):
                continue
            if suite.digest(folder/'seal.json') != ref['seal']:
                raise ValueError('Different historical batch')
            seal = json.loads((folder/'seal.json').read_bytes())
            for doc in consume.authenticated(folder/'records.jsonl', seal['evidence']):
                trial = doc['slot']['trial']
                if trial not in cls.slots:
                    continue

                def send(step, body, timeout):
                    return doc['calls'][step-1]['response']

                reference.interact(cls.slots[trial], cls.sessions/trial, send, cls.prefix, boundaries=True)
        cls.good = cls.sessions/'vstd-2-pb03'

    cells = dict(benchmark.blocks(suite.roster()))

    def read(self, root=None, recheck=None):
        return list(comparison.read_panel(root or self.sessions, self.items, 'offline-replay',
                                          self.prefix, recheck, boundaries=True))

    def test_consistent_repeats(self):
        rows = self.read()
        self.assertEqual(len(rows), 5)
        self.assertEqual(sum(r['reward'] == 1 for r in rows), 3)
        self.assertEqual(comparison.response_audit(rows)['returned_model'], 'deepseek-flash')

    def test_identical_artifacts_from_separate_responses(self):
        # Two materializers. The original controllers have different input layouts.
        for key in ('pb03', 'pb06', 'pb02'):
            with self.subTest(key=key), TemporaryDirectory() as d:
                root = Path(d)
                items = [i for i in suite.roster() if i['key'] == key]
                for item, slot in suite.schedule(items):
                    def send(step, body, timeout):
                        actions = [('read', dict(file=f)) for f in ('spec.md', item['file'])]
                        answer = public_probe.scripted(step, actions + [('test', {}), ('submit', {})])
                        answer['id'] = f"{slot['trial']}-{step}"
                        return answer

                    reference.interact(item, root/slot['trial'], send, self.prefix, boundaries=True)
                rows = list(comparison.read_panel(root, items, 'script', self.prefix, boundaries=True))
                self.assertEqual((len(rows), len({r['source'] for r in rows})), (5, 1))
                self.assertEqual(comparison.response_audit(rows)['returned_model'], 'offline-control')

    def test_same_solve_in_five_directories(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            for trial in self.slots:
                shutil.copytree(self.good, root/trial)
            with self.assertRaisesRegex(ValueError, 'Repeated response'):
                self.read(root, root/'scores')

    def test_reused_id_and_mixed_model(self):
        file = self.good/'api-02.response.json'
        first = json.loads((self.good/'api-01.response.json').read_bytes())['response']['id']
        for override in [dict(id=first), dict(id=''), dict(model='different')]:
            with replace(file, lambda x: dict(x, response=dict(x['response'], **override))):
                with self.assertRaises(ValueError):
                    self.read()

    def test_missing_or_extra_receipt(self):
        src = self.good/'api-01.response.json'
        spare = self.good/'api-99.response.json'
        src.rename(spare)
        try:
            with self.assertRaises(ValueError):
                self.read()
            shutil.copy(spare, src)
            with self.assertRaises(ValueError):
                self.read()
        finally:
            spare.replace(src)

    def test_trace_request_and_grades(self):
        for path, change in [
                ('session/trace.json', lambda data: data[:-1]),
                ('api-01.json', lambda data: dict(data, request={})),
                ('stop.json', lambda data: dict(data, reason='time_limit')),
                ('current.jsonl', lambda data: dict(data, reward=0)),
                ('terminal.json', lambda data: dict(data, reward=True)),
                ('reserved.json', lambda data: dict(data, source_sha256='0'*64))]:
            with self.subTest(path=path), replace(self.good/path, change):
                with self.assertRaises(ValueError):
                    self.read()

    def test_matching_copies_of_the_wrong_verifier(self):
        def change(data):
            return dict(data, verifier='0'*64)

        with replace(self.good/'reserved.json', change), replace(self.good/'reserved/result.json', change):
            with self.assertRaisesRegex(ValueError, 'Held-out receipt drift'):
                self.read()

    def test_swapped_configs_keep_all_marginal_counts(self):
        items = suite.roster(True)[:2]
        rows = [dict(config=i['config'], trial=s['trial']) for i, s in suite.schedule(items)]
        counts = Counter(r['config'] for r in rows)
        rows[0]['config'], rows[1]['config'] = rows[1]['config'], rows[0]['config']
        self.assertEqual(counts, Counter(r['config'] for r in rows))
        with self.assertRaisesRegex(ValueError, 'misassigned'):
            benchmark.summarize(rows, items)

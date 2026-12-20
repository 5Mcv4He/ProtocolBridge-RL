from collections import Counter,defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.phase_iv6 import coverage as c, intake


class Baseline(TestCase):
    def setUp(self):
        self.pin = json.loads((c.ROOT/'intake.json').read_text())

    def test_fixed_deficit(self):
        original = c.ROOT/'original.jsonl'
        self.assertEqual(c.digest(original),self.pin['files']['original'])
        rows = list(c.read(original))
        self.assertEqual(len(set(x['config'] for x in rows)),1471)
        self.assertEqual(sum(max(0,3-x['starts']) for x in rows),2684)
        self.assertEqual(len({t for r in rows for t in r['history']}),1829)
        jobs = list(c.order(rows))
        self.assertEqual(len({j['trial'] for j in jobs}),2689)
        self.assertEqual(Counter(j['wave'] for j in jobs),{1:1413,2:1276})
        add = Counter(j['config'] for j in jobs)
        for r in rows:
            self.assertEqual(add[r['config']],max(0,3-r['reviewed']))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'queue'
            self.assertEqual(c.freeze(path,jobs),self.pin['files']['queue'])
            with self.assertRaises(FileExistsError):
                c.freeze(path,[])
            self.assertEqual(c.digest(path),self.pin['files']['queue'])

    def test_capacity_denominators_from_original_audits(self):
        raw = defaultdict(Counter)
        for d in c.read(Path('experiments/phase-iv5/capacity.jsonl')):
            a = d['audit']
            limits = d['slot']['limits']
            g = raw[limits['actions'],limits['tests']]
            g.update(starts=1,submitted=int(a['submitted']),success=int(a['reward']==1),
                     failed=int(a['reward']==0),binary=int(a['reward'] is not None),
                     invalid=int(a['submitted'] and a['reward'] is None),
                     unsubmitted=int(not a['submitted']))
        doc = Path('docs/paired-engineering.md').read_text()
        self.assertEqual(len(raw),4)
        self.assertIn('| 动作上限 | 公开测试上限 | 提交 / 启动 | 成功 / 启动 | 终稿未测试 / 提交 |',doc)
        for item in self.pin['capacity']:
            g = raw[item['actions'],item['tests']]
            self.assertEqual(g,{k:item[k] for k in g})
            self.assertEqual(g['starts'],g['submitted']+g['unsubmitted'])
            self.assertEqual(g['submitted'],g['binary']+g['invalid'])
            self.assertEqual(g['binary'],g['success']+g['failed'])
            self.assertIn('| {actions} | {tests} | {submitted}/{starts} | {success}/{starts} | {untested}/{submitted} |'.format(**item),doc)

    def test_missing_qualification_is_not_zero_launch(self):
        cases = list(intake.candidates())
        self.assertEqual(len(cases),self.pin['unmatched'])
        self.assertTrue(all(x['gate'] and x['reason'] and 'reward' not in x for x in cases))
        self.assertEqual(len({x['version'] for x in cases}),len(cases))

    def test_no_binary_without_submission(self):
        with self.assertRaises(ValueError):
            c.capacity([dict(phase='IV.5',cohort='capacity',limits=dict(actions=10,tests=2),
                             submitted=False,reward=0)])

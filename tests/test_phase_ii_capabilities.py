import copy
from pathlib import Path
import tempfile
import unittest

from research.phase_ii import capabilities as cap, repairs


class Sampling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows,_=cap.load()

    def test_distinct_conditions(self):
        c=cap.diversity(self.rows)
        self.assertEqual(c['conditions'],148)
        self.assertEqual(c['distinct_pairs'],148)
        self.assertEqual(len(set(c['aliases'].values())),6)
        self.assertEqual(c['uses']['provenance_review'],1)
        self.assertEqual(sum(c['activities'].values()),148)
        for model in ('qwen','deepseek'):
            self.assertEqual(sum(c['patterns'][model].values()),147)

    def test_cost_and_failure_are_different(self):
        data=cap.retrospective(self.rows,24)['deepseek']
        self.assertEqual(data['cost']['successes'],23)
        self.assertEqual(data['failure']['successes'],2)
        later=[dict(r,reward=None,seconds=0) if r['repeat']==3 else r for r in self.rows]
        for policy,item in cap.retrospective(later,24)['deepseek'].items():
            self.assertEqual(item['trials'],data[policy]['trials'])
            self.assertEqual(item['null'],24)
        with self.assertRaises(ValueError):
            cap.select(self.rows,'cost',1)

    def test_published_results(self):
        text=Path('docs/capability-study.md').read_text()
        for provider,summary in cap.retrospective(self.rows,24).items():
            name={'deepseek':'DeepSeek','qwen':'Qwen'}[provider]
            for k,title in [('cost','低成本'),('coverage','覆盖'),('failure','已知失败'),('hybrid','综合')]:
                values=' | '.join(format(summary[k][metric],',') for metric in
                                ('groups','interfaces','activities','successes','null','repairs','tokens'))
                self.assertIn(f'| {name} {title} | {values} |',text)

    def test_family_and_base_not_interchangeable(self):
        selection=cap.select([r for r in self.rows if r['provider']=='deepseek'],'hybrid',24)
        self.assertEqual(len(set(t['base'] for t in selection)),24)
        self.assertTrue(all(not t['review_condition'] for t in selection))
        self.assertLess(len(set(t['keep_together'] for t in selection)),24)

    def test_repair_exports(self):
        tasks=list(repairs.inventory())
        self.assertEqual(len(tasks),4)
        with tempfile.TemporaryDirectory() as tmp:
            for row,item in tasks:
                dest=Path(tmp)/item['condition']
                files=repairs.materialize(row,item,dest)
                self.assertEqual({p.name for p in dest.iterdir()},{row['file'],'spec.md'})
                self.assertEqual(cap.ck.sha(files[row['file']]),row['source'])
                self.assertNotEqual(item['condition'],row['condition'])
                self.assertEqual(item['keep_together'],row['keep_together'])
        row,item=tasks[0]
        jobs=copy.deepcopy(item['controls'])
        jobs[0]['category']='compile_error'
        with (repairs.ROOT/'challenges.jsonl').open() as f:
            evidence=list(map(cap.json.loads,f))
        with self.assertRaises(ValueError):
            repairs.derive(row,evidence,jobs)
        with self.assertRaises(ValueError):
            repairs.parent(dict(row,review_condition=True))

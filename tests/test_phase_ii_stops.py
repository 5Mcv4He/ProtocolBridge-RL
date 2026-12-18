import unittest
from research.phase_ii import repeat,study,effects
from research.phase_ii.report import load,buckets


class Blocks(unittest.TestCase):
    def test_rotation(self):
        plans=repeat.assignment(load()[0])
        self.assertEqual(len({z['trial'] for z in plans}),32)
        for group in buckets(plans,'task').values():
            self.assertEqual([len(g) for g in buckets(group,'arm').values()],[2]*4)
        self.assertEqual(len(buckets(plans,'condition')),4)
        initial=study.review(study.ROOT/'block1')
        first={(z['task'],z['arm']):z for z in initial}
        replicas=[{**first[z['task'],z['arm']],**z} for z in plans]
        self.assertEqual(len(repeat.check(initial,replicas)),16)
        with self.assertRaises(ValueError):
            repeat.check(initial,replicas[:-1])

    def test_public_simulator_interruption(self):
        item=study.v.read(study.ROOT/'block1/block1-01-05.json')
        row=study.replay(item)
        self.assertEqual(row['pre_grade_interruptions'],0)
        self.assertEqual(row['public_grades'],1)
        self.assertIsNone(row['reward'])
        self.assertEqual(row['grade_seconds'],row['role_seconds']['public'])
        next(iter(item['public'].values()))['stage']='before_grade'
        with self.assertRaises(ValueError):
            study.replay(item)

    def test_baseline_timing(self):
        results=effects.analyze('pilot')['total']
        self.assertEqual(results['public_grades'],22)
        self.assertAlmostEqual(results['grade_seconds'],sum(results['grade_by_role'].values()))

    def test_second_call_stopped_before_grade(self):
        item=study.v.read(study.ROOT/'block2/block2-01-00.json')
        row=study.replay(item)
        self.assertEqual((row['tests'],row['public_grades'],row['pre_grade_interruptions']),(2,1,1))
        self.assertIsNone(row['reward'])
        self.assertFalse(row['submitted'])
        self.assertFalse(item['trace'][-1]['observation_delivered'])
        item['public']['public-06']['source_sha256']='0'*64
        with self.assertRaises(ValueError):
            study.replay(item)

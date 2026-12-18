from collections import Counter
import unittest
from research.phase_ii import hold,efficiency,study
from task_families.io_patch_v1 import patch


class TimingBoundaries(unittest.TestCase):
    def test_perturbation_and_dual_parsers(self):
        items=list(hold.inventory())
        self.assertEqual(len({z['condition'] for z,_ in items}),4)
        self.assertEqual(len({z['initial'] for z,_ in items}),2)
        self.assertEqual(len({z['spec'] for z,_ in items}),2)
        spec=items[0][1]['spec.md']
        a=hold.boundary(spec)
        b=hold.boundary(spec.replace('40 to 120','41 to 120'))
        self.assertEqual(a['y'],[-120,320])
        self.assertEqual(b['y'],[-119,320])
        self.assertEqual(a['z'],[-230,430])
        for row in hold.load()[0]:
            if row['task'].startswith('io_patch_') and row['submitted']:
                z=hold.ck.read(hold.STUDY/'training'/(row['trial']+'.json'))
                spec=z['initial']['spec.md']
                src=z['submission']
                base=hold.json.loads(spec.split('```json')[1].split('```')[0])
                self.assertEqual(hold.parse(spec,src,True),
                                 hold.json.loads(patch.apply(base,src.encode())))

    def test_invalid(self):
        for text in ('{"a":[0,1],"a":[0,1],"b":[1,1],"y":[0,1],"z":[0,1]}',
                     '{"a":[true,1],"b":[1,1],"y":[0,1],"z":[0,1]}'):
            with self.assertRaises(ValueError):
                hold.parse('',text,False)

    def test_timing_failures(self):
        rows=list(hold.observations())
        self.assertEqual((len(rows),sum('y.min' in (z['miss'] or []) for z in rows)),(14,13))
        self.assertEqual(Counter(x['condition'] for x in hold.slots()),
                         {s['condition']:2 for s,_ in hold.inventory()})

    def test_distinct_times(self):
        root=study.ROOT
        for name,n in [('pilot',38),('block1',177),('spool',54)]:
            rows=list(map(hold.json.loads,(root/(name+'-timing.jsonl')).read_text().splitlines()))
            report=efficiency.report(root/name,rows)
            self.assertEqual(report['grade']['calls'],n)
            rows[0]['times'][0]['duration']*=2
            with self.assertRaises(ValueError):
                efficiency.validate(rows[0],hold.ck.read(root/name/(rows[0]['trial']+'.json')))

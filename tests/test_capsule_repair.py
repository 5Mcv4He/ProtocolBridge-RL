import unittest
from copy import deepcopy

from task_families.capsule_repair_v1 import task, pins, acceptance
from scripts import activity_pool_v5 as pool


class CapsuleRepairs(unittest.TestCase):
    def test_matrix_and_lineage(self):
        plan = pins.read(pins.PLAN)
        self.assertEqual(plan['builds'],72)
        for proof in pins.DEST.glob('*.json'):
            item = plan['objects'][proof.stem]
            rows = pins.read(proof)
            pins.verify(item,rows)
            self.assertEqual(len({r['bench'] for r in rows}),3)
            for k,v in [('checked_edges',99), ('archive',rows[1]['archive']),
                        ('reward',0), ('source',rows[1]['source']), ('simulation_exit',1)]:
                corrupt = deepcopy(rows)
                corrupt[0][k] = v
                with self.assertRaises(ValueError):
                    pins.verify(item,corrupt)
            with self.assertRaises(ValueError):
                pins.verify(item,rows[:-1])

    def test_material(self):
        self.assertEqual(task.plan(),pins.read(task.FAMILY))
        for path in task.GATES.glob('*.json'):
            key = path.stem
            meta,files,_,shape = task.material(key)
            self.assertEqual(shape['task'],key)
            self.assertEqual(meta['condition'],'capsule_site')
            first = files['workspace/bridge.sv']
            self.assertEqual(first,acceptance.fixture(key))
            self.assertNotEqual(first,acceptance.fixture(key,True))
            self.assertEqual(acceptance.representative(key),{23:'x2p_queue_single_v1',
                             25:'x2p_routed_queue_v1',27:'x2p_router_compact_v1'}[shape['count']])

    def test_submission_regression(self):
        for path in task.SDK.glob('*.json'):
            meta,_,_,_ = task.material(path.stem)
            proof = pins.read(path)
            acceptance.validate(path.stem,meta,proof)
            proof['terminal'] = proof['jobs'][1]
            with self.assertRaises(ValueError):
                acceptance.validate(path.stem,meta,proof)

    def test_requires_independent_campaign(self):
        for path in acceptance.POSITIVE.glob('*.json'):
            receipt = pins.read(path)
            acceptance.positive(path.stem,receipt)
            receipt['job']['campaign']['archive'] = pins.read(pins.HOME/'campaigns'/(path.stem+'-reference.json'))['archive']
            with self.assertRaises(ValueError):
                acceptance.positive(path.stem,receipt)
        for row in pool.additions():
            if row['domain']=='x2p':
                with self.assertRaises(ValueError):
                    pool.resolve(dict(runtime=row['runtime'],base_task_id=row['base'],source_files={},
                                      trials=[dict(task_id=row['task_id'])]))

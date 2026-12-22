import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import second_pass,portable


class RealSensorMistakes(unittest.TestCase):
    def test_exhaustive_failures(self):
        rows = list(second_pass.examples())
        self.assertEqual(len(rows),20)
        self.assertEqual(len({r['problem'] for r,p,s in rows}),20)
        self.assertEqual(len({r['parent_trial'] for r,p,s in rows}),20)
        checks = [portable.compare(p,s,p.source('alternate')) for r,p,s in rows]
        self.assertTrue(all(x['fixed'] and not x['errors'] for x in checks))
        self.assertEqual(len({x['start_behavior'] for x in checks}),19)
        self.assertEqual(len({x['behavior'] for x in checks}),6)

    @unittest.skipUnless(os.getenv('PB_IV'),'Set PB_IV for real grading')
    def test_failure_and_repair(self):
        prefix = Path(os.environ['PB_IV'])
        r,p,src = next(second_pass.examples())
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'target.sv'
            path.write_text(src)
            before = second_pass.grade(r['problem'],path,prefix)
            self.assertEqual(before['reward'],0)
            self.assertNotIn('diagnosis',before)
            with self.assertRaises(ValueError):
                second_pass.grade('not-a-problem',path,prefix)
            path.write_text(p.source('alternate'))
            result = second_pass.grade(r['problem'],path,prefix,diagnose=True)
            self.assertEqual(result['reward'],1)
            self.assertGreater(len(result['diagnosis']['fixed']),0)
            self.assertEqual(result['diagnosis']['fraction'],1)

    def test_sensor_industry_mapping(self):
        from research.phase_v import sensor,consume,suite
        from research.phase_iv6.coverage import read
        from research.phase_ii.audit import fingerprint
        import json
        models = {p.name:p for p in sensor.design.objects()}
        observed = {}
        for ref in consume.authenticated(second_pass.INDEX,second_pass.PIN):
            folder = second_pass.INDEX.parent/ref['batch']
            seal = json.loads((folder/'seal.json').read_bytes())
            for d in consume.authenticated(folder/'records.jsonl',seal['evidence']):
                if d['audit']['reward'] is not None:
                    observed.setdefault(d['audit']['source'],d)
        self.assertEqual(len(observed),30)
        for item in read(suite.ROOT/'probe-sensor-vcs.jsonl'):
            d = observed.pop(item['delivery'])
            self.assertEqual(item['trial'],d['slot']['trial'])
            p = models[d['slot']['task']]
            m,rtl,expect = sensor.compact.prepare(p,d['submission'].encode(),'heldout')
            self.assertEqual((item['bench'],item['vectors'],item['source']),
                             tuple(map(fingerprint,(m[0],m[1],rtl))))
            self.assertEqual((item['expect'],item['compile_exit'],item['run_exit']),(expect,0,0))
            sensor.verify(item,item)
            self.assertEqual(item['status']=='pass',d['audit']['reward']==1)
        self.assertFalse(observed)

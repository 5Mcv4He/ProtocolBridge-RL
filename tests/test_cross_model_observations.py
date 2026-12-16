"""Checks on offline behavior and resource projections, with no provider or EDA requests."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from research import cross_model_id_space as ids, cross_model_search as search
from research.cross_model_resource_rows import measure
from research.cross_model_v1.episode import read, sha


class Observations(unittest.TestCase):
    def test_id_space(self):
        _, start = ids.records()
        with self.assertRaisesRegex(ValueError, 'Mismatch'):
            ids.classify(start, [(0,)*5]*13)
        space = ids.build()['space']
        self.assertEqual(sorted(space['signatures'].values()), [1,1,2,2,2,2,509,6112])
        self.assertEqual(space['winning'], [[7,1,34],[12,2,30]])

    def test_replay_requires_original_inputs(self):
        inventory = read(search.ROOT/'inventory-0062.json')
        key = next(key for key, item in inventory['results'].items()
                   if item['task'].startswith('diag_detect_') and
                   (search.ROOT/'training'/(key+'.json')).exists())
        trial = read(search.ROOT/'training'/(key+'.json'))
        self.assertTrue(search.analyze(trial)['events'])
        trial['initial']['tests.json'] += ' '
        with self.assertRaises(ValueError):
            search.analyze(trial)

    def test_nested_grade_cost(self):
        with TemporaryDirectory() as name:
            root = Path(name)
            grade = root/'grade'
            grade.mkdir()
            meta = grade/'result.json'
            suite = grade/'cases.json'
            suite.write_text('[1,2]')
            evidence = dict(source_sha256='abc',compile_exit=0,cases=[dict(simulation_exit=0)]*2)
            meta.write_text(json.dumps(evidence))
            pins = dict(compile_exit=0,simulation_exit=0,source='abc',role='terminal')
            campaign = dict(source='abc',suite=sha(suite),result=sha(meta),cases=2)
            result = dict(schema='bridge-site-v1',source_sha256='abc',evaluation_role='terminal',
                          handoff=pins,campaign=campaign,compile_calls=2,simulation_calls=3)
            count = measure(result, root)
            self.assertEqual((count['compile'],count['simulation'],count['simulation_timed']),(2,3,0))
            with self.assertRaisesRegex(ValueError, 'Unmatched'):
                measure(dict(result,simulation_calls=1), root)
            suite.write_text('[2,1]')
            with self.assertRaisesRegex(ValueError, 'Changed'):
                measure(result,root)

    def test_capsule_cost_binds_role_from_sealed_timer_and_parent(self):
        from research.cross_model_resource_rows import capsule_work
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            p = path/'pins'
            (p/'evidence').mkdir(parents=True)
            (p/'evidence.tgz').write_bytes(b'archive')
            candidate = p/'evidence/candidate.sv'
            candidate.write_text('bridge')
            identity = dict(source=sha(candidate), bench='bench', manifest='manifest', plan='plan')
            (p/'evidence/request.json').write_text(json.dumps(dict(identity=identity)))
            pins = dict(identity, compile_exit=0, simulation_exit=0, reward=1, archive=sha(p/'evidence.tgz'))
            record = dict(evaluation_role='public', source_sha256=sha(candidate), handoff=pins,
                          compile_calls=1, simulation_calls=1)
            cost = capsule_work(record,path,'public')
            self.assertEqual((cost['compile'],cost['simulation'],cost['simulation_timed']), (1,1,0))
            with self.assertRaises(ValueError):
                capsule_work(record,path,'heldout')
            with self.assertRaises(ValueError):
                capsule_work(dict(record,evaluation_role='terminal'),path,'terminal')
            for key in ('archive','bench','source','plan'):
                with self.assertRaises(ValueError):
                    capsule_work(dict(record,handoff=dict(pins,**{key:'changed'})),path,'public')

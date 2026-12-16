"""Read-only checks on the historical reconstruction and conservative evaluation groups."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from research import cross_model_restoration as history, cross_model_family_split as split
from research import cross_model_checker_retest as paired


class HistoricalViews(unittest.TestCase):
    def test_history(self):
        data = history.read(history.OUTPUT)
        self.assertEqual(history.summarize(data['rows']),data)
        self.assertEqual((data['records'],data['tasks'],data['bases'],data['groups']),(49,30,13,33))
        rows = data['rows']
        for altered in (rows[1:],rows[::-1],rows+[rows[-1]]):
            with self.assertRaisesRegex(ValueError,'order'):
                history.summarize(altered)
        rows[0]['condition']['spec']='wrong'
        with self.assertRaisesRegex(ValueError,'mapping'):
            history.summarize(rows)

    def test_plan_identity_before_binding(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'plan.json'
            path.write_text('{}')
            with self.assertRaisesRegex(ValueError,'frozen plan'):
                history.validate(path,next(iter(history.targets().values())))

    def test_parent_closure(self):
        result = split.build()
        self.assertEqual(result,history.read(split.OUTPUT))
        self.assertEqual((result['previous'],result['current'],len(result['crossing'])),(30,21,17))
        owners = {k:g for g,keys in result['keep_together'].items() for k in keys}
        for row in history.read(history.OUTPUT)['rows']:
            condition = row['condition']
            self.assertEqual(owners[condition['task']],owners[condition['base']])

    def test_multiple_edges_preserve_previous_group(self):
        groups = {'a':['a','a2'],'b':['b'],'c':['c'],'d':['d']}
        forward = split.merge(groups,{'a2':'b','c':'b'})
        self.assertEqual(forward['keep_together'],{'a':['a','a2','b','c'],'d':['d']})
        self.assertEqual(forward,split.merge(groups,{'c':'b','a2':'b'}))
        with self.assertRaises(ValueError):
            split.merge(groups,{'x':'a'})
        with self.assertRaises(ValueError):
            split.merge(dict(groups,b=['a','b']),{})

    def test_checker_inputs_and_balance(self):
        with TemporaryDirectory() as d:
            p = Path(d)/'example'
            p.write_text('no external requests')
            scope = paired.design(p)
        records=scope['records']
        self.assertEqual(len({r['condition']['initial'] for r in records}),6)
        for i,r in enumerate(records):
            task,files,g = paired.material(r)
            self.assertEqual(g.key,r['condition']['base'])
            self.assertEqual(set(files),{'spec.md','checker.sv'})
            self.assertEqual(task['public_tests'],4)
            slots = [s for s in scope['schedule'] if s['index']==i]
            self.assertEqual([s['provider'] for s in slots],list(paired.MODELS)[::-1 if i%2 else 1])
        self.assertEqual(len(scope['schedule']),12)
        records[0]['condition']['initial']=records[1]['condition']['initial']
        with self.assertRaises(ValueError):
            paired.material(records[0])

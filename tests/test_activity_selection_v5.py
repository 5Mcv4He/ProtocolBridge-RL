import unittest
from unittest.mock import patch
from scripts import activity_selection_v5 as batch
from research import selection_cost_v4 as study


class Selection(unittest.TestCase):
    def test_query_once(self):
        common = dict(domain='ahb',verification='pin',start='empty',base='bridge',
                      objective_group='detect_or_isolate',required_faults=['identity'])
        rows = [dict(common,goal='detect'),dict(common,goal='isolate'),
                dict(common,goal='isolate',base='second',objective_group='isolate')]
        with patch.object(batch,'catalog',return_value=iter(rows)) as catalog:
            result = batch.select([{},dict(compact=True),dict(base='bridge',goal='isolate'),
                                   dict(domain='ahb',fault='identity',compact=True,goal='isolate'),
                                   dict(start='empty',fault='wrong'),dict(verification='other')])
            catalog.assert_called_once_with()
        self.assertEqual(result,[rows,[rows[0],rows[2]],[rows[1]],[rows[2]],[],[]])

    def test_budget(self):
        for inputs in [[],None,[{}]*101]:
            with self.assertRaises(ValueError):
                batch.select(inputs)
        with self.assertRaises(ValueError):
            list(batch.query([],compact='false'))
        with self.assertRaises(TypeError):
            list(batch.query([],private=True))

    def test_trial_order_is_bound(self):
        self.assertNotEqual(study.ordered_hash([1,2]),study.ordered_hash([2,1]))
        self.assertEqual(study.ordered_hash(dict(a=1,b=2)),study.ordered_hash(dict(b=2,a=1)))

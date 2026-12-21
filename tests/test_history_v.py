import copy
import unittest
from research.phase_v import history,links


class Materials(unittest.TestCase):
    def test_refused_edit(self):
        action = dict(action=dict(tool='edit',content='value'),executed=True)
        self.assertEqual(len(history.edits({'trace':[action,dict(action,executed=False),action]})),2)

    def test_links(self):
        def old(t,k):
            return dict(trial=t,joint=k,phase='IV',initial=t,spec=t,submitted=False,family=t)
        a,b,c = old('a','first'),old('b','second'),old('c','second')
        d = dict(old('d',None),phase='V',component='shared',parent_trial='a')
        e = dict(old('e',None),phase='V',component='shared')
        group = [a,b,c,d,e]
        versions = dict(a=[],b=['v1'],c=[],d=[],e=['v1'])
        result = links.connect(copy.deepcopy(group),versions)
        self.assertEqual(result['previous'],{'first':1,'second':2})
        self.assertEqual(result['combined'],{'first':5})
        with self.assertRaises(ValueError):
            links.connect(group[:-1],versions)
        with self.assertRaises(ValueError):
            links.connect([a,b,c,dict(d,parent_trial='missing'),e],versions)

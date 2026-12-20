from copy import deepcopy
from unittest import TestCase

from research.phase_iv6 import checkpoint, partial
from research.phase_iv6.coverage import read, digest


class Cut(TestCase):
    def test_cut(self):
        index = checkpoint.DATA/'through-0878.jsonl'
        self.assertEqual(digest(index),checkpoint.PIN)
        items = list(read(index))
        self.assertEqual(items[:3],list(read(checkpoint.DATA/'index.jsonl')))
        q = [r for item in items for r in read(checkpoint.DATA/item['batch']/'results.jsonl')]
        self.assertEqual(len(q),len({r['trial'] for r in q}))
        self.assertEqual((len(q),sum(r['reviewed'] for r in q),sum(r['submitted'] for r in q),
                          sum(r['reward']==1 for r in q),sum(r['reward']==0 for r in q)),
                         (878,873,827,422,396))

    def test_partial(self):
        doc, = [d for d in read(checkpoint.DATA/'core-0782-0878/sessions.jsonl')
                if d['schema']=='truncated-scope-1']
        used = set()
        a = partial.replay(doc,used)
        self.assertEqual((a['requests'],a['tokens'],a['tests'],a['reward']),(5,41977,1,None))
        with self.assertRaises(ValueError):
            partial.replay(doc,used)
        for path in ('submission','trace','calls','public'):
            other = deepcopy(doc)
            if path=='submission':
                other[path]=''
            if path=='trace':
                other[path][-1]['observation_delivered']=False
            if path=='calls':
                other[path][-1]['request']='bad'
            if path=='public':
                next(iter(other[path].values()))['source_sha256']='bad'
            with self.assertRaises((ValueError,AssertionError)):
                partial.replay(other,set())


class RepeatComparison(TestCase):
    def test_nulls_are_not_failures(self):
        from research.phase_iv6.switches import summary
        base = dict(historical_starts=1,previous='correct',group='x',unchanged_file=False,
                    tokens=250,prior_tokens=300)
        rows = [dict(base,current=k) for k in ('null','interrupted','pending','failed','correct')]
        rows += [dict(base,current='failed',historical_starts=2),dict(base,group='y',current='failed')]
        x = summary(rows)
        self.assertEqual((x['frame'],x['singletons'],x['pending'],x['observed']),(7,6,1,5))
        self.assertEqual((x['binary_pairs'],x['changed_binary']),(3,2))
        self.assertEqual(x['group_equal_change_rate'],0.75)

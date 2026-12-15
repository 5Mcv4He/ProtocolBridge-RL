import unittest

from research.activity_value_v3 import components, correction, grammar, HOME, read


class Review(unittest.TestCase):
    def test_transitive(self):
        tags = {'one':{'x'}, 'two':{'y'}, 'three':{'x','y'}, 'other':{'z'}}
        self.assertEqual(components(tags),[('one','three','two'),('other',)])
        with self.assertRaises(ValueError):
            components({'bad':set()})

    def test_invalid_is_not_a_functional_failure(self):
        old = dict(status='INVALID',sha256='a',received=True,action=1)
        new = dict(status='PASS',sha256='b',received=True,action=3)
        self.assertTrue(correction([old,new],'b',1))
        for tests in [[dict(old,received=False),new],[dict(old,status='FAIL'),new],
                      [old,dict(new,action=0)],[old,dict(new,received=False)]]:
            self.assertFalse(correction(tests,'b',1))
        self.assertFalse(correction([old,new],'c',1))
        self.assertFalse(correction([old,new],'b',None))

    def test_replay_grammars(self):
        rows = grammar(read(HOME/'R/results.json')['rows'])
        self.assertEqual(len(rows),13)
        self.assertEqual(sum(t['accepted_grouped'] and not t['accepted_strict'] for t in rows),2)
        self.assertFalse(any(t['observed']=='INVALID' and t['accepted_grouped'] for t in rows))

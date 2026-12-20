from copy import deepcopy
from unittest import TestCase

from research.phase_iv6 import radio, radio_review, renewal
from research.phase_iv6.coverage import ROOT, read, digest


class Renewal(TestCase):
    def test_primary(self):
        bindings = list(read(ROOT/'bindings.jsonl'))
        entries, slots = renewal.campaign.inventory(renewal.LEGACY)
        self.assertEqual({r['condition'] for r in slots},{b['condition'] for b in bindings})
        self.assertEqual(sum(b['paused'] for b in bindings),5)
        self.assertEqual(len(bindings),148)
        for b in bindings:
            r = entries[b['condition']]
            self.assertEqual((b['scope'],b['task'],b['version']),(r['kind'],r['task_id'],r['gate']))

    def test_stops(self):
        old = dict(config='x',provider='deepseek',model='deepseek-flash',trial='prev',
                   reviewed=True,reward=1,tokens=3200)
        first = dict(old,trial='iv6-1-prev',reward=None,category='infrastructure_storage',
                     interrupted=True,reviewed=False,tokens=700)
        cell = dict(config='x',profile='example',task='ctrl',history=['prev'],prior='prev',
                    add=2,reviewed=1,starts=1,mean_tokens=3200)
        second = dict(first,trial='iv6-2-prev',reviewed=True,category='agent_incomplete',interrupted=False)
        get = lambda *records:list(renewal.allocation([cell],[old],list(records)))
        self.assertEqual([x['trial'] for x in get(first,second)],['supplement-iv6-1-prev'])
        self.assertEqual(get(first,second,dict(old,trial='supplement-iv6-1-prev')),[])
        for invalid in ([first,first],[dict(first,category='unclassified')],[dict(first,config='y')],
                        [dict(second,trial='supplement-iv6-1-prev')]):
            with self.assertRaises(ValueError):
                get(*invalid)


class Radio(TestCase):
    def test_publication(self):
        path = ROOT/'radio.jsonl'
        self.assertEqual(digest(path),radio_review.PIN)
        rows = list(read(path))
        radio_review.check(rows)
        for key,value in [('status','pass'),('first_read',1),('source','changed')]:
            modified = deepcopy(rows)
            modified[2]['open'][key] = value
            with self.assertRaises(ValueError):
                radio_review.check(modified)

    def test_parity_and_release(self):
        good = radio.packet(255,8)
        self.assertEqual(good,'111111111')
        lines = ['bit 11']*9 + ['park 10','park 10','release 0','done']
        def check(lines):
            return radio.compare('\n'.join(lines),[good])[0]
        self.assertEqual(check(lines),'pass')
        self.assertEqual(check(lines[:-1]),'incomplete')
        for n,bad,reason in [(0,'bit 00','undriven_or_unknown'),(1,'bit 10','payload'),
                             (8,'bit 10','parity'),(11,'release 1','park')]:
            edited = list(lines)
            edited[n] = bad
            self.assertEqual(check(edited),reason)

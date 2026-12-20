import json
from copy import deepcopy
from unittest import TestCase

from research.phase_iv6 import cycle,partial
from research.phase_iv6.coverage import read,digest


class Completion(TestCase):
    def test_reconcile(self):
        index = cycle.DATA/'through-2698.jsonl'
        self.assertEqual(digest(index),cycle.PINS[2698])
        items = list(read(index))
        self.assertEqual(items[:16],list(read(cycle.DATA/'through-1413.jsonl')))
        receipts = {}
        for batch in items:
            folder = cycle.DATA/batch['batch']
            self.assertEqual(digest(folder/'manifest.json'),batch['seal'])
            meta = json.loads((folder/'manifest.json').read_text())
            self.assertEqual(digest(folder/'results.jsonl'),meta['results'])
            for r in read(folder/'results.jsonl'):
                self.assertNotIn(r['trial'],receipts)
                receipts[r['trial']] = r
        self.assertEqual(len(receipts),2698)
        stops = {k for k,r in receipts.items() if not r['reviewed']}
        self.assertEqual(len(stops),9)
        self.assertEqual({'supplement-'+k for k in stops},{k for k in receipts if k.startswith('supplement-')})
        for k in stops:
            self.assertIsNone(receipts[k]['reward'])
            self.assertEqual(receipts[k]['config'],receipts['supplement-'+k]['config'])

    def test_inconclusive(self):
        doc, = [d for d in read(cycle.DATA/'core-2565-2661/sessions.jsonl') if d['schema']=='timeout-scope-1']
        seen = set()
        a = partial.replay(doc,seen)
        self.assertEqual((len(seen),a['tokens'],a['tests'],a['reward']),(11,42030,4,None))
        self.assertFalse(a['submitted'])
        for field in ('terminal','slot','stop','times'):
            other = deepcopy(doc)
            if field=='terminal':
                other[field]['reward'] = 0
            elif field=='slot':
                other[field]['trial'] = 'copied'
            elif field=='stop':
                other[field]['reason'] = 'submitted'
            else:
                other[field]['public-12'] = dict(seconds=1,role='public')
            with self.assertRaises(ValueError):
                partial.replay(other,set())

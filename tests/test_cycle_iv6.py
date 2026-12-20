from collections import Counter
import json
import unittest

from research.phase_iv6 import cycle, review


class OriginalFrame(unittest.TestCase):
    def test_sealed_first_wave(self):
        folder = cycle.DATA
        path = folder/'through-1413.jsonl'
        self.assertEqual(cycle.digest(path),cycle.WAVE1)
        batches = list(cycle.read(path))
        self.assertEqual(batches[:10],list(cycle.read(folder/'through-0878.jsonl')))
        counts = Counter()
        seen = set()
        requests = set()
        for entry in batches:
            root = folder/entry['batch']
            self.assertEqual(cycle.digest(root/'manifest.json'),entry['seal'])
            manifest = json.loads((root/'manifest.json').read_bytes())
            for kind in ('results','sessions'):
                self.assertEqual(cycle.digest(root/(kind+'.jsonl')),manifest[kind])
            for row,doc in zip(cycle.read(root/'results.jsonl'),cycle.read(root/'sessions.jsonl'),strict=True):
                key = doc['slot']['trial']
                self.assertNotIn(key,seen)
                self.assertEqual(row['trial'],key)
                seen.add(key)
                counts[doc['terminal']['reward']] += 1
                self.assertEqual(doc['terminal']['reward'],row['reward'])
                counts['submit'] += 'submission' in doc
                counts['reviewed'] += row['reviewed']
                for call in doc['calls']:
                    rid = call['response']['id']
                    self.assertNotIn(rid,requests)
                    requests.add(rid)
                    counts['tokens'] += call['response']['usage']['total_tokens']
        self.assertEqual(counts,{1:687,0:633,None:93,'submit':1332,'reviewed':1407,'tokens':55795641})
        self.assertEqual(len(requests),13139)
        self.assertEqual(len(seen),1413)

    def test_disagreement_is_not_general_permission(self):
        for sha,key in review.AUDITED.items():
            doc = dict(audit=dict(source=sha,reward=0,category='transition_mismatch'),
                       slot=dict(trial=key+'-copy'))
            with self.assertRaises(ValueError), review.evidence(doc):
                pass

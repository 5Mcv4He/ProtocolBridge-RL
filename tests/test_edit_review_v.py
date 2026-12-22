from copy import deepcopy
import os
from pathlib import Path
from unittest import TestCase,skipUnless

from research.phase_v import edit_review as review, registry


class IntermediateTrials(TestCase):
    def test_unseen_intermediate(self):
        data = registry.trace('host-v1-w2-06',latest=True)
        doc = data['transcript']
        self.assertFalse(data['record']['submitted'])
        self.assertIsNone(data['record']['reward'])
        edits,exposed = review.events(doc)
        last = edits[-1]
        self.assertNotIn(last['observation']['source_sha256'],exposed)
        self.assertEqual(last['action_index'],doc['slot']['limits']['actions'])
        last['action']['content'] += ' '
        with self.assertRaisesRegex(ValueError,'Changed edit'):
            review.events(doc)

    def test_candidate_binding(self):
        path = review.ROOT/'intermediate-vcs.jsonl'
        rows = list(review.consume.authenticated(path,review.PIN))
        self.assertEqual(len(rows),4)
        self.assertEqual(len({r['trial'] for r in rows}),3)
        for r in rows:
            data = registry.trace(r['trial'],latest=True)
            self.assertNotEqual(data['record']['reward'],1)
            edits,exposed = review.events(data['transcript'])
            candidate, = (e for e in edits if e['action_index']==r['action'])
            self.assertEqual(review.fingerprint(candidate['action']['content']),r['candidate'])
            self.assertNotIn(r['candidate'],exposed)
            review.verify(r,r)
            changed = deepcopy(r)
            changed['observations'] -= 1
            with self.assertRaises(ValueError):
                review.verify(r,changed)

    @skipUnless(os.getenv('PB_IV'),'Icarus prefix required')
    def test_all_edits(self):
        report = review.audit(Path(os.environ['PB_IV']))
        self.assertEqual((report['trials'],report['edits'],report['any_pass']),(144,591,54))
        self.assertEqual(len(report['lost']),3)
        for r in report['lost']:
            for hit in r['passing']:
                self.assertFalse(hit['tested'])
                self.assertEqual(min(hit['tests_left'],hit['actions_left']),0)

import json
from unittest import TestCase

from research.phase_iii import industrial_review as review


class PairedRuns(TestCase):
    def test_response(self):
        originals = review.response_samples()
        rows = json.loads((review.ROOT/'response-vcs.json').read_text())
        counts = review.audit('response',originals,rows)['results']
        self.assertEqual(counts,{'pass':12,'counterexample':8,'vcs_only_pass':2})
        for k,v in [('observations',1),('mode','wrong'),('source','a'*64),('compile_exit',1),
                    ('run_sha256','bad'),('run_seconds',0)]:
            with self.assertRaises(ValueError):
                review.compare(dict(rows[0],**{k:v}),originals[0])

    def test_pairing(self):
        originals = [r for r in review.bank.records('write-gap.jsonl')
                     if r['trial']=='guarded-repair-4']
        rows = json.loads((review.ROOT/'pairing-vcs.json').read_text())
        for r in originals:
            review.gap.check(r,r)
        counts = review.audit('pairing',originals,rows)['results']
        self.assertEqual(counts,{'pass':12,'counterexample':6})
        with self.assertRaises(ValueError):
            review.audit('pairing',originals,rows[::-1])

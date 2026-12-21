from collections import Counter
from unittest import TestCase
from research.phase_v.intake import DATA, digest, read, matrix, scorecard


class Frame(TestCase):
    def test_preserve_obligations(self):
        path = DATA/'original.jsonl'
        self.assertEqual(digest(path),'ed42f80ed43f3d62ef1eb996216789df2d414cdcd830b7f463533564e0d49c31')
        rows = list(read(path))
        self.assertEqual(len({x['id'] for x in rows}),91)
        work = [k for x in rows for k in x['work_items']]
        self.assertEqual(len(work),len(set(work)))
        for x,r in zip(rows,matrix.requirements(),strict=True):
            self.assertEqual({k:x[k] for k in r},r)
            self.assertEqual(x['ledger'],scorecard.LEDGER)
            self.assertEqual(x['work_items'],[x['id']+'/'+k for k in x['gaps']])
        self.assertEqual(Counter(k for x in rows for k in x['gaps']),
                         dict(no_matching_observation=32,build_or_qualify=32,
                              repetition_gap=25,verify_current_entry=9,limited_base_coverage=17,
                              no_second_confirmed_group=47,one_artifact_type_or_unknown=49))

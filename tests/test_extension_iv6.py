import unittest
from unittest.mock import patch
from research.phase_iv6 import continuation, pinned
from research.phase_iv6.coverage import digest, read
from argparse import Namespace


class ExtensionTests(unittest.TestCase):
    def test_receipts(self):
        args = Namespace()
        pinned.release(args)
        root,seal = args.continuation
        self.assertEqual(digest(root/'index.jsonl'),seal)
        names = set()
        for x in read(root/'index.jsonl'):
            self.assertEqual(digest(root/x['batch']/'seal.json'),x['seal'])
            for doc in read(root/x['batch']/'records.jsonl'):
                self.assertNotIn(doc['slot']['trial'],names)
                names.add(doc['slot']['trial'])
        self.assertEqual(len(names),169)

    def test_overlap(self):
        fake = [dict(scope='B',key=str(n),action='calibrate by family') for n in range(741)]
        fake[3]['action'] = 'isolate'
        history = [dict(trial=str(i),config=str(i),phase='IV.5',reviewed=i!=1) for i in range(741)]
        overlaps = [dict(phase='IV.6',study_role='allowance',trial='cap',config='0',reviewed=True)]
        with patch.object(continuation,'registry',return_value=fake):
            self.assertEqual([r['deficit'] for r in continuation.deficits(history,overlaps)][:4],[1,3,2,0])
            with self.assertRaises(ValueError):
                list(continuation.deficits(history,overlaps*2))

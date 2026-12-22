import unittest
from collections import Counter

from research.phase_v import snapshots as s


class Backfill(unittest.TestCase):
    def test_closed(self):
        latest,stats = s.CLOSED.validate()
        self.assertEqual(stats['reviewed_extended'],{'3':1003,'5':27,'8':95})
        self.assertNotIn('repetition_gap',latest['remaining'])
        self.assertEqual(stats['moves']['cleared']['repetition_gap'],25)
        self.assertEqual(stats['overall']['launches'],4015)
        self.assertEqual(s.release.audit(s.release.DATA/'results')['overall']['launches'],3995)
        self.assertEqual(s.backfill()['complete'],20)

    def test_repairs(self):
        folder = s.CLOSED.directory
        rows = list(s.consume.authenticated(folder/'recheck.jsonl',
                    'e4582abb283d1411e835a12ac1d38e077a5b6f40a29302dec42836a045472c74'))
        self.assertEqual(len({r['trial'] for r in rows}),162)
        self.assertEqual(sum(r['new'] for r in rows),19)
        self.assertEqual(Counter((r['reward'],r['held'],r['interruption']['status']) for r in rows),
                         {(1,1,'pass'):43,(0,0,'counterexample'):119})
        table, = s.consume.authenticated(folder/'contrasts.jsonl',
                     '260103e7b7f2e96fce80c427ce32659255aecc616936e91dd82eeb4edcff98f2')
        self.assertEqual(table['root'],s.CLOSED.current)
        arms = table['contrasts']['recovery']['overall']
        self.assertEqual({k:(v['success'],v['starts']) for k,v in arms.items()},
                         {'archive':(21,84),'plain':(22,84)})

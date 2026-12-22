from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import clocked_audit as audit, snapshots


class ClockedEvidence(unittest.TestCase):
    def test_scope(self):
        _,stats = snapshots.CLOCKED.validate()
        self.assertEqual(stats['overall']['launches'],4321)
        items = list(audit.cb.CASES.catalog())
        self.assertEqual(len({i['key'] for i,_,_ in items}),124)
        self.assertEqual(len({i['family'] for i,_,_ in items}),17)
        evidence = audit.frozen('controls')
        self.assertEqual(Counter(r['problem'] for r in evidence),{i['key']:4 for i,_,_ in items})
        for row in evidence:
            self.assertEqual(row['reward'],int(row['label'] in ('own','alternate')))

    def test_binding(self):
        _,slot,_ = next(audit.cb.BRIDGE.catalog())
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'new'
            with self.assertRaises(KeyError):
                audit.cb.BRIDGE.bind(dict(slot,initial='x'),path)
            self.assertFalse(path.exists())
            audit.start('bridgepair-round2-000',path)
            self.assertEqual({p.name for p in path.iterdir()},{'target.sv','spec.md'})
            self.assertIn('N+2',(path/'spec.md').read_text())
            with self.assertRaises(FileExistsError):
                audit.start('bridgepair-round2-000',path)
        self.assertEqual(len({r['problem'] for r in audit.frozen('followups')}),5)
        with self.assertRaises(ValueError):
            audit.workspace('bridgepair-round1-000')

    def test_intervention(self):
        rows = audit.frozen('factorial')
        self.assertEqual({(r['capture'],r['retire']):r['assigned']['reward'] for r in rows},
                         {(False,False):0,(True,False):0,(False,True):0,(True,True):1})
        self.assertTrue(all(r['opposite']['reward']==0 for r in rows))
        self.assertEqual(sum(r['assigned']['reward'] for r in audit.frozen('fixes')),4)
        with self.assertRaises(ValueError):
            audit.restore('unrelated')

    def test_crossover(self):
        originals = {r['trial']:r for r,_ in audit.samples()}
        self.assertEqual(len(originals),6)
        rows = audit.frozen('crossed')
        for r in rows:
            self.assertEqual(originals[r['trial']]['source'],r['delivery'])
            self.assertEqual(r[r['assigned']]['strict']['reward'],r['reward'])
            self.assertEqual(r['byte' if r['assigned']=='word' else 'word']['strict']['reward'],0)
        self.assertEqual(sum(r['reward'] for r in rows),1)
        self.assertEqual(sum(r['probes']['early']['status']=='pass'
                             for r in audit.frozen('prior') if not r['current']),1)

    def test_invalid_receipt(self):
        receipt = audit.frozen('timing-vcs')[0]
        job = {k:receipt[k] for k in ('delivery','vectors','expect')}
        self.assertEqual(len(list(audit.check_event(job,receipt))),2)
        for bad in [dict(source='bad',delivery='bad'),dict(run_exit=1),dict(status='unresolved')]:
            with self.assertRaises((KeyError,ValueError)):
                list(audit.check_event(job,dict(receipt,**bad)))

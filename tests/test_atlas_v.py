import json
from collections import Counter
from pathlib import Path
import unittest
from research.phase_iv6.coverage import digest,read
from research.phase_v import atlas,sensitivity


class Atlas(unittest.TestCase):
    def test_snapshot(self):
        root = Path('experiments/phase-v/development')
        manifest = root/'atlas600.jsonl'
        self.assertEqual(digest(manifest),'121718206608ca46c62500a82d6a9bd44437385643a29c45f65b38756c4d0472')
        self.assertEqual(digest(root/'summary600.jsonl'),
                         '80e11a14527b50c0fc49b943c2bf267324fc2ae2aa122b692bcb71b749c074ad')
        summary, = read(root/'summary600.jsonl')
        trials = set()
        counts = Counter()
        entries = [(root,d['index'],d['sha256']) for d in read(manifest)]
        entries += [(atlas.DATA/'calibration',f'{bank.stem}-12.jsonl',pin)
                    for bank,pin in atlas.consolidate.PANELS]
        for folder,name,pin in entries:
            self.assertEqual(digest(folder/name),pin)
            for r in read(folder/name):
                d = folder/r['batch']
                self.assertEqual(digest(d/'seal.json'),r['seal'])
                seal = json.loads((d/'seal.json').read_bytes())
                self.assertEqual(digest(d/'records.jsonl'),seal['evidence'])
                for document in read(d/'records.jsonl'):
                    t = document['slot']['trial']
                    self.assertNotIn(t,trials)
                    trials.add(t)
                    counts[document['audit']['reward']] += 1
        self.assertEqual(counts,{0:201,1:366,None:33})
        self.assertEqual(summary['new']['submitted']-counts[0]-counts[1],4)
        self.assertEqual(len(trials),summary['new']['records'])
        self.assertEqual(sum(summary['lineage']['combined'].values())+summary['lineage']['unlinked'],
                         summary['cumulative']['records'])

    def test_sensitivity_does_not_overwrite_history(self):
        def row(t,f,group):
            return dict(trial=t,family=f,joint=group,initial=t,spec=t,phase='IV',submitted=False)
        before = [row('A','first','a'),row('B','second','b')]
        added = [dict(row('C','first','a'),phase='V',component='bank'),
                 dict(row('D','second','a'),phase='V',component='bank')]
        edits = {t:[] for t in 'ABCD'}
        self.assertEqual(sensitivity.view(before,added,edits,('family',))['groups'],2)
        self.assertEqual(sensitivity.view(before,added,edits,('component','family'))['groups'],1)
        self.assertEqual([r['joint'] for r in before],['a','b'])

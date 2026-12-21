import unittest
from pathlib import Path
from research.phase_iv6.coverage import read
from research.phase_v import checksum_review,diversity,extension,industrial,ladders,slot_cases,sticky_review,workbench

BASE = Path('experiments/phase-v/development')


class EvidenceTests(unittest.TestCase):
    def test_seen_outcomes(self):
        for proof,batch,trial in [
                (sticky_review,'supervisors-round2-from060',sticky_review.TRIAL),
                (checksum_review,'frames-round3-from000',checksum_review.TRIAL),
                (slot_cases,'slots-round3-from012','slots-round3-012'),
                (slot_cases,'slots-round2-from000','slots-round2-002'),
                (slot_cases,'slots-round2-from012','slots-round2-022')]:
            d, = [r for r in read(BASE/batch/'records.jsonl') if r['slot']['trial']==trial]
            self.assertEqual(d['audit']['reward'],0)
            self.assertEqual(proof.evidence(d['slot'],d['submission'])['trial'],trial)
            for wrong,text in [(d['slot'],d['submission']+' '),
                               (dict(d['slot'],trial='unverified'),d['submission'])]:
                with self.assertRaises(ValueError):
                    proof.evidence(wrong,text)

    def test_distinct_physical_reviews(self):
        runs = list(industrial.meter())
        self.assertEqual(len(runs),len({(x['pin'],x['line'],x['tool']) for x in runs}))
        counts = industrial.tally([r for r in runs if r.get('trial') in slot_cases.CASES])
        self.assertEqual(counts['simv']['jobs'],9)
        self.assertEqual(counts['VCS']['jobs'],9)

    def test_only_recorded_interruption(self):
        for k,values in extension.STOPPED.items():
            bank = workbench.BANKS[k]
            _,jobs = extension.fourth(bank)
            rows = []
            for (trial,config),(item,slot) in zip(sorted(values.items()),jobs,strict=True):
                self.assertEqual(item['config'],config)
                rows.append(dict(config=config,trial=trial,interrupted=True,stop='public_infrastructure'))
                rows.extend(dict(config=config,trial=x,interrupted=False) for x in ['b','c',slot['trial']])
            extension.verify(bank,rows)
            with self.assertRaises(ValueError):
                extension.verify(bank,[dict(r,interrupted=False) for r in rows])

    def test_missing_targets_do_not_connect(self):
        def make(t,p,y):
            x = dict.fromkeys(diversity.INPUTS,p)
            if y:
                x.update(dict.fromkeys(diversity.OUTPUTS,y))
            return dict(x,trial=t)
        rows = [make('1','a',None),make('2','b',None),make('3','a','first'),make('4','c','second')]
        rows[-1]['label'] = 'first'
        ids = diversity.connected(rows)
        self.assertEqual(ids['1'],ids['4'])
        self.assertNotEqual(ids['1'],ids['2'])

    def test_family_weight_does_not_duplicate_large_families(self):
        def cell(name,a,b):
            return dict(family=name,measures=dict(a=dict(success=a,starts=3),b=dict(success=b,starts=3)))
        result = ladders.difference([cell('x',0,3),cell('x',0,3),cell('y',3,0)],'a','b')
        self.assertEqual(result['family_weighted'],0)
        self.assertEqual(result['pair_weighted'],1/3)

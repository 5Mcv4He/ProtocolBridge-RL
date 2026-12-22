from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import unittest

from research.phase_iv6.coverage import digest
from research.phase_v import clock_delivery as delivery, clock_rollover as roll
from research.phase_v import clock_release as release, clock_wave as wave


class ResearchDelivery(unittest.TestCase):
    def test_null_is_not_missing(self):
        self.assertEqual(Counter(delivery.label(r) for r in
          ({'reward':0},{'reward':0.0},{'reward':None},{},{'reward':1.0})),
          {'0':2,'1':1,'null':1,'unknown':1})
        with self.assertRaises(ValueError):
            delivery.label({'reward':True})

    def test_exhaustive_driver(self):
        words = list(roll.programs())
        self.assertEqual(len(set(words)),216)
        # Observable replacement at byte two. The real submission catches up at byte three.
        for tag,left in [('detect',16),('separate',24)]:
            hits = []
            for a,b in words:
                verdict = roll.judge(tag, f'[{a},{b}]')
                if verdict['reward']==1:
                    hits.append((a,b))
                if b<8 or a<left:
                    self.assertEqual(verdict['category'],'no_witness')
            self.assertEqual(hits,[(left,8)])
            self.assertEqual(roll.judge(tag,f'[{left},9]')['category'],'nonminimal')
            for bad in ('[true,8]', '[24,8,1]', '[25,8]', '[0,8]', '[24,10]', '[8.0,8]', 'x', b'\xff'):
                self.assertIsNone(roll.judge(tag,bad)['reward'])

    def test_delivery_scope(self):
        meta = release.manifest()
        self.assertEqual(meta['plan'],wave.PLAN)
        summary, = release.table('summary')
        stats = summary['results']
        self.assertEqual(stats['starts'],366)
        self.assertEqual(stats['binary'],stats['success']+stats['failures'])
        self.assertEqual(stats['submitted']+stats['unsubmitted'],stats['starts'])
        self.assertEqual(summary['response_ids']['added'],stats['requests'])
        self.assertEqual(summary['response_ids']['prior_unique'],36707)
        self.assertEqual(len(list(release.table('paired'))),183)
        self.assertEqual(summary['census']['records'],17541+366)
        self.assertEqual(summary['census']['stage'],4321+366)
        self.assertEqual(summary['census']['raw_stage']['1']-summary['census']['current_stage']['1'],35)
        self.assertEqual(set(meta['cross']),{r['batch'] for r in release.refs()})
        self.assertEqual(len(meta['cross']),33)
        for ref in release.refs():
            key = ref['batch']
            self.assertEqual(digest(wave.DATA/'checks'/(key+'.jsonl')),meta['cross'][key])
            folder = wave.DATA/'sessions'/key
            self.assertEqual(digest(folder/'seal.json'),ref['seal'])
            seal = json.loads((folder/'seal.json').read_bytes())
            self.assertEqual(digest(folder/'records.jsonl'),seal['evidence'])
        self.assertEqual(release.trace(roll.TRIAL),roll.original(wave.DATA/'sessions'))
        for tag in ('industry','vcs','collisions','controls'):
            self.assertTrue(list(release.table(tag)))

    def test_starter_and_contrast(self):
        folder = wave.DATA/'sessions'
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            items = [roll.start(folder,k,work/k) for k in roll.TASKS]
            self.assertEqual(len({x['problem'] for x in items}),3)
            self.assertTrue(all(x['parents']==[roll.TRIAL] for x in items))
            self.assertEqual(digest(work/'repair/target.sv'),roll.BASE)
            self.assertEqual(items[1]['initial'],items[2]['initial'])
            path = work/'detect/stimulus.json'
            path.write_text('[16,8]')
            self.assertEqual(roll.score(folder,'detect',path,None)['reward'],1)
            self.assertEqual(roll.score(folder,'separate',path,None)['reward'],0)
            d = work/'clockv5-w1-002'
            d.mkdir()
            (d/'records.jsonl').write_text('{}\n')
            with self.assertRaises(ValueError):
                roll.original(work)

    @unittest.skipUnless(os.environ.get('PB_IV'),'Requires Icarus Verilog')
    def test_dual_review_and_replay(self):
        prefix = Path(os.environ['PB_IV'])
        folder = wave.DATA/'sessions'
        self.assertEqual(list(roll.exercise(folder,prefix)),list(release.table('controls')))
        bank = wave.clocked_entry.qualified(channels=True)
        key, jobs = wave.roster(bank)[1]
        rows, stats = wave.batch(bank,folder,release.refs()[1],jobs,set(),prefix)
        r, = [r for r in rows if r['trial']==roll.TRIAL]
        self.assertEqual(r['gap']['source'],roll.BASE)
        self.assertEqual(r['gap']['public'],'pass')
        self.assertEqual(r['reward'],0)
        self.assertFalse(r['repair'])
        self.assertEqual(stats['launches'],len(jobs))
        with self.assertRaises(ValueError):
            wave.batch(bank,folder,release.refs()[1],jobs[::-1],set(),prefix)

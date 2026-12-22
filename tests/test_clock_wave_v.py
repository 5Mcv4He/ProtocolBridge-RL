import os
from pathlib import Path
import unittest

from research.phase_v import clock_cross as cross, clock_metrics as metrics, clock_review
from research.phase_v import clock_wave as wave
from research.phase_iii import exchange


class Wave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = wave.clocked_entry.qualified(channels=True)
        cls.jobs = list(wave.schedule(cls.bank))
        cls.index = {i['key']:(i,s,z) for i,s,z in cls.bank.catalog()}

    def test_frozen_exclusions_and_pairs(self):
        self.assertEqual(self.jobs,list(wave.consume.authenticated(
            wave.DATA/'enrollment.jsonl',wave.PLAN)))
        self.assertEqual(len(self.jobs),366)
        old = {i['key'] for i,s,z in wave.clocked_bank.BRIDGE.catalog()}
        self.assertEqual({r['problem'] for r in self.jobs},set(self.index)-old)
        self.assertEqual(len(wave.roster(self.bank)),33)
        for a,b in zip(self.jobs[::2],self.jobs[1::2],strict=True):
            x,y = [self.index[r['problem']][1] for r in (a,b)]
            self.assertEqual(a['wave'],b['wave'])
            self.assertEqual(a['batch'],b['batch'])
            self.assertEqual(a['group'],b['group'])
            self.assertEqual(x['initial'],y['initial'])
            self.assertNotEqual(x['spec'],y['spec'])
            self.assertEqual(x['limits'],y['limits'])

    def test_count_launches_not_test_attempts(self):
        rows = [dict(problem='x',config='c',wave=k+1,reward=r,source='a') for k,r in enumerate([0,1,None])]
        result = metrics.stability(rows)
        self.assertAlmostEqual(result['pass_at'][1],1/3)
        self.assertAlmostEqual(result['pass_at'][2],2/3)
        self.assertEqual(result['pass_at'][3],1)
        self.assertNotIn(5,result['pass_at'])
        with self.assertRaises(ValueError):
            metrics.stability(rows[:2]+[dict(rows[2],config='other')])
        with self.assertRaises(ValueError):
            metrics.stability([rows[0],rows[0],rows[-1]])

    def test_same_source_cannot_win_both(self):
        pair = []
        for side in (0,1):
            candidate = dict(source='same',assigned=dict(reward=1),response='own')
            x = dict(tested_before=False,first=None,final=candidate,other=1-side,side=side)
            pair.append(dict(group='p',wave=1,spec=side,problem=side,initial='s',
                             family='f',trial=str(side),activity='a',cross=x))
        with self.assertRaisesRegex(ValueError,'Identical file'):
            list(metrics.links(pair))
        pair[0]['cross']['final'] = None
        row, = metrics.links(pair)
        self.assertFalse(row['final']['complete'])
        self.assertFalse(row['clean'])
        self.assertEqual(row['final']['hits'],1)

    def test_replay_hook_is_scoped(self):
        old = exchange.behavior
        with self.assertRaisesRegex(ValueError,'Nested review'):
            with clock_review.review(self.bank,[],None):
                with clock_review.review(self.bank,[],None):
                    self.fail()
        self.assertIs(exchange.behavior,old)

    @unittest.skipUnless(os.environ.get('PB_IV'),'Requires Icarus Verilog')
    def test_cross_score(self):
        i,s,(_,_,start,(_,bank,device,p,q)) = self.index[self.jobs[0]['problem']]
        other = q if device==p else p
        prefix = Path(os.environ['PB_IV'])
        for code,outcome in [(start,0),(device.source(bank.engine.design.LEGAL[0]),1),
                             (other.source(bank.engine.design.LEGAL[0]),0)]:
            self.assertEqual(cross.grade(self.bank,s,code,prefix)['reward'],outcome)
        with self.assertRaisesRegex(ValueError,'Unconfirmed public gap'):
            clock_review.witness(self.bank,s,device.source(bank.engine.design.LEGAL[0]),prefix)
        with self.assertRaises(ValueError):
            cross.grade(self.bank,dict(s,initial='stale'),start,prefix)

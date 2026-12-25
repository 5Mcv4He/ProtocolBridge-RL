import json
import os
import tempfile
import unittest
from pathlib import Path

from research.phase_vi.assets import pin
from research.phase_vi.clocked import observe
from research.phase_vi.factory import Job, qualify
from research.phase_vi.pipeline import ingest, database, write
from research.phase_vi.screen import eligible
from research.phase_vi.sequences import Sequence, gate

R = """module target(input clk, rst, input [1:0] d, output reg q);
always @(posedge clk) if (rst) q <= 0; else q <= d[0];
endmodule"""
S = R.replace('d[0]', 'd[1]')


class Reuse(unittest.TestCase):
    def test_ingestion(self):
        with tempfile.TemporaryDirectory() as d:
            index=Path(d)/'test.db'
            path=Path(d)/'test.ndjson'
            item=dict(family='controller',task='pulse',source=R,id='1',lineage='group',spec='v1')
            path.write_text(json.dumps(item))
            ingest(index,path)
            ingest(index,path)
            path.write_text(json.dumps({**item,'source':S}))
            with self.assertRaises(ValueError):
                ingest(index,path)
            with database(index) as db:
                self.assertEqual(db.execute('select sha from revision').fetchall(),[(pin(R),)])
            write(Path(d)/'receipt',item)
            with self.assertRaises(ValueError):
                write(Path(d)/'receipt',{})

    def test_guard(self):
        for src in (R+" "+R,R+'\n`include "external"',R.replace('0;', '$finish;'),R+'\ninitial begin end'):
            self.assertNotEqual(eligible(src),'module')

    @unittest.skipUnless(os.getenv('IV'),'requires Icarus')
    def test_distinguish(self):
        job=Sequence(R,S,[])
        rows=[observe(src)['values'] for src in (R,S)]
        info=gate(job,*rows)
        self.assertEqual(info['length'],1)
        self.assertEqual(job.grade('[[0],0,0]')[:2],(0,'insufficient_detection'))
        self.assertIsNone(job.grade('[[true],0,0]')[0])
        with self.assertRaises(ValueError):
            gate(job,rows[1],rows[0])

    @unittest.skipUnless(os.getenv('IV') and os.getenv('YS'),'requires Icarus and Yosys')
    def test_difference(self):
        a='module target(input [1:0] d,output q);assign q=|d;endmodule'
        job=Job('witness',a,a.replace('|d','&d'),{},[])
        self.assertEqual([r[0] for r in qualify(job)['results']],[0,1])
        self.assertEqual(job.grade('1')[0],1)
        self.assertIsNone(job.grade('4')[0])

    def test_activity(self):
        from research.phase_vi.activity import WORDS, objectives, transitions, assess
        values=[''.join(str(x%2) for x in (w[-1],w[0])) for w in WORDS]
        scores=objectives(values)
        self.assertEqual(scores,transitions(values))
        self.assertEqual(assess(scores,(0,1,0))[0],1)
        self.assertEqual(assess(scores,(0,0,0))[0],0)

    def test_cut(self):
        from research.phase_vi.review import review,rows
        t=review()['totals']
        self.assertEqual((t['launches'],t['pass'],t['fail'],t['null']),(54,16,26,12))
        self.assertEqual((t['requests'],t['tokens'],t['submitted']),(435,1210994,48))
        self.assertEqual(len(rows('structural')),60)
        self.assertEqual(len(rows('mapped')),15)
        self.assertEqual(sum(d['reused']!=d['fresh'] for d in rows('fresh')),1)
        self.assertTrue(all(d['fresh']==d['industrial'] for d in rows('fresh')))

    def test_pin(self):
        from research.phase_vi.review import rows,ROOT
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            (folder/'pins.json').write_bytes((ROOT/'pins.json').read_bytes())
            (folder/'trials.ndjson').write_text('{}\n')
            with self.assertRaises(ValueError):
                rows('trials',folder)

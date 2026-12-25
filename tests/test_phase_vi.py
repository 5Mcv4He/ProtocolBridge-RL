import unittest.mock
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

    def test_report(self):
        from research.phase_vi.review import ROOT,review
        from hashlib import sha256
        for name,digest in json.loads((ROOT/'pins.json').read_text()).items():
            self.assertEqual(sha256((ROOT/name).read_bytes()).hexdigest(),digest)
        report=(ROOT/'README.md').read_text().splitlines()
        stats=review()
        for key,total in [*stats['batches'].items(),('合计',stats['totals'])]:
            line=next(row for row in report if row.startswith('| '+key+' |'))
            keys=('launches','submitted','pass','fail','null','requests','tokens')
            self.assertEqual([int(v.strip().replace(',','')) for v in line.split('|')[3:-1]],
                             [total[k] for k in keys])

    def test_uart_census(self):
        from research.phase_vi.review import rows
        cases=rows('uart')
        self.assertEqual(len(cases),26)
        self.assertEqual(len({(d['task'],d['sha']) for d in cases}),26)
        finals=[d for d in cases for _,kind,_ in d['parents'] if kind=='submission']
        self.assertEqual((len(finals),len({d['sha'] for d in finals})),(16,14))
        self.assertTrue(all(d['opened']['reward']==d['vip']['reward']==1 for d in finals))
        self.assertEqual(sum(d['vip']['reward'] is None for d in cases),1)

    def test_pin(self):
        from research.phase_vi.review import rows,ROOT
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            (folder/'pins.json').write_bytes((ROOT/'pins.json').read_bytes())
            (folder/'trials.ndjson').write_text('{}\n')
            with self.assertRaises(ValueError):
                rows('trials',folder)

    def test_distinct_answers(self):
        from research.phase_vi.review import rows
        from research.phase_vi.diversity import describe
        entries={d['task']:d for d in rows('sequence-index')}
        self.assertEqual(len(entries),729)
        stats=describe(entries)
        self.assertEqual((stats['answers']['distinct'],stats['words']['distinct']),(524,113))
        self.assertEqual(stats['connected']['largest'],676)

    def test_reject_changed_batch(self):
        from research.phase_vi.batch import execute
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            altered=root/'case.ndjson'
            altered.write_text(json.dumps(dict(family='io',task='status',lineage='local',
                                  id='1',spec='s',source='fragment')))
            with unittest.mock.patch.dict(os.environ,{'IV':d,'VL':d,'YS':str(altered)}):
                for exe in ('iverilog','vvp','verilator_bin'):
                    folder=root/'bin'
                    folder.mkdir(exist_ok=True)
                    (folder/exe).touch()
                first=execute(altered,root/'run')
                self.assertEqual(first,execute(altered,root/'run'))
                write(root/'run'/'fake'/'gate',{})
                with self.assertRaises(ValueError):
                    execute(altered,root/'run')

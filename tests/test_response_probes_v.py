import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research.phase_v import (cancel_gate, diagnostic, public_probe, response_data, response_history,
                              response_report, response_selection, standard_faults)
from research.phase_v.response_entry import BANK, DATA, gate, read
from task_families.response_slots import probe_grade, probes, enumerate_probes as search


class ResponseProbes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        entries = list(diagnostic.register(responses=True).values())
        cls.entries = [r for r in entries if r[0] is BANK]
        cls.cancel = [r for r in entries if r[0] is not BANK]
        cls.prefix = Path(os.environ['PB_IV']) if 'PB_IV' in os.environ else None

    def test_panel(self):
        self.assertEqual(len(self.entries),18)
        self.assertEqual(len({e[2]['initial'] for e in self.entries}),3)
        self.assertEqual(len({e[2]['spec'] for e in self.entries}),9)
        with self.assertRaises(ValueError):
            diagnostic.register(responses=True,adaptive=True)
        with self.assertRaises(ValueError):
            diagnostic.guard({'name':self.entries[0][2]['task']},self.entries[0])

    def test_domains(self):
        ordered, tagged = probes.OPS
        self.assertEqual([len(search.programs(f)) for f in probes.OPS],[208,5664])
        self.assertIsNone(probes.evaluate(ordered,'WW'))
        self.assertIsNone(probes.evaluate(ordered,'AAOR'))
        self.assertIsNone(probes.evaluate(tagged,'A00E'))
        self.assertEqual(probes.evaluate(tagged,'Aex'),probes.expected('error'))
        self.assertEqual(len(probes.evaluate(tagged,'AE0')),6)
        self.assertEqual(len(probes.evaluate(tagged,'AEx')),5)
        self.assertEqual(len(probes.evaluate(tagged,'AB00F1')),6)

    def test_shortest(self):
        answers = [set(search.solutions(p)) for p in probes.objects()]
        self.assertEqual(sum(map(len,answers)),2229)
        self.assertEqual(len(set.union(*answers)),2229)
        self.assertEqual(list(gate.coverage()),list(read(DATA/'coverage.jsonl')))
        for p in probes.objects():
            for w in search.solutions(p):
                self.assertEqual(probe_grade.diagnose(p,w),'pass')
            self.assertNotEqual(probe_grade.diagnose(p,probe_grade.parse(
                p.base,p.source('debug').encode())),'pass')

    def test_invalid(self):
        for val in (b'[]', b'{}', b'0', b'[0]', b'[""]', b'[[]]', b'["A"]'+b' '*256,
                    b'["X"]',b'["A","B","A","B","A","B","A"]',b'\xff'):
            self.assertIsNone(probe_grade.parse(probes.design.BURST,val))

    def test_replay_phases(self):
        reset, release = standard_faults.episodes('10\n00\n01\n11\n10\n00',6)
        self.assertEqual((reset,release),({0,3,4},{1,5}))
        r = standard_faults.classify({0,1,2},reset,release)
        self.assertEqual((r['first_reset'],r['pattern'],r['later']),(True,'both',1))
        self.assertEqual(standard_faults.classify({3},reset,release)['pattern'],'reset_only')
        with self.assertRaises(ValueError):
            standard_faults.episodes('10\n00',2)

    def test_tail_drain_included(self):
        word = tuple('AWOR')
        r = response_history.summary({0,5},{word:0},{'a':{word}})
        self.assertEqual((r['reset_differences'],r['sample'],r['affected_optima']['a']),(1,5,1))

    def test_evidence(self):
        doc, = read(DATA/'summary.jsonl')
        self.assertEqual(response_report.measurements(),{k:v for k,v in doc.items() if k!='industry'})
        self.assertEqual(doc['scripted']['status']['correct'],[2,6,10,14])
        self.assertEqual(doc['scripted']['pass_only']['correct'],[2,4,6,8])
        self.assertEqual(doc['clocked']['reset_first'],34)
        self.assertEqual(doc['clocked']['patterns']['reset_only'],9)

    def test_public_failure_continues(self):
        entry = self.entries[0]
        job = entry[-1]
        answer = probes.encode(search.solutions(job)[0])
        def exchange(step,body,timeout):
            if step==1:
                return public_probe.scripted(step,[('read',dict(file='spec.md')),
                    ('read',dict(file=BANK.filename)),('edit',dict(file=BANK.filename,
                    content=job.source('debug'))),('test',{})])
            self.assertIn('insufficient_detection',body['messages'][-1]['content'])
            self.assertNotIn('incorrect_partition',body['messages'][-1]['content'])
            return public_probe.scripted(step,[('edit',dict(file=BANK.filename,content=answer)),('submit',{})])
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'run'
            cfg = entry[1]['config']
            r = diagnostic.interact(cfg,out,exchange,self.prefix,panel='responses')
            first = diagnostic.first_score(cfg,out,self.prefix,expected=r['evidence'],responses=True)
            self.assertEqual((first['first']['terminal']['category'],r['reward']),('incorrect_partition',1))
            (out/'input'/BANK.filename).write_text(answer)
            with self.assertRaises(ValueError):
                diagnostic.audit(cfg,out,self.prefix,expected=r['evidence'],responses=True)

    def test_broken_simulator(self):
        job = self.entries[0][-1]
        with TemporaryDirectory() as tmp, patch.object(probe_grade.base.challenge,'simulate',
                return_value={'status':'compile_error'}):
            path = Path(tmp)/BANK.filename
            path.write_text(job.source('debug'))
            with self.assertRaises(ValueError):
                probe_grade.Grade(job,self.prefix).evaluate(path,'terminal')

    def test_blind(self):
        self.assertEqual(response_selection.attempt(self.entries[0],self.prefix,True),
                         response_report.load('choices')[18])

    @unittest.skipUnless('PB_CODEC' in os.environ,'Provide the pinned tokenizer')
    def test_research_only(self):
        rows = response_data.examples(Path(os.environ['PB_CODEC']),self.prefix)
        response_data.authorize(rows)
        self.assertEqual(sum(1+len(list(response_data.alternatives(r))) for r in rows),4500)
        rows[0]['partition'] = 'train'
        with self.assertRaises(ValueError):
            response_data.authorize(rows)

    def test_cancellation(self):
        family = cancel_gate.design
        self.assertEqual(len(self.cancel),12)
        self.assertEqual(family.schedule('A00C'),'partial')
        self.assertEqual(family.schedule('AB00C'),'joint')
        self.assertEqual(family.schedule('ACA00'),'joint')
        self.assertIsNone(family.schedule('A00A00'))
        self.assertIsNone(family.schedule('AC0'))
        self.assertEqual(list(cancel_gate.exhaustive()),response_report.load('cancel-universe'))
        self.assertEqual([x['common'] for x in response_report.challenge()['shared']],[1,12])

    def test_fault_factorization(self):
        records = response_report.load('beat-open')
        self.assertEqual(sum(r['original'] for r in records),2)
        for r in records:
            self.assertEqual(r['drained']['later'],0 if r['progress'] else 7088)
            self.assertEqual(r['cancel'],[] if r['mask'] else [1])
            self.assertEqual(r['panels']['terminal']['differences']==0,r['mask'] and r['progress'])

    def test_cancellation_agent(self):
        entry = self.cancel[-1]
        goal = entry[-1]
        self.assertTrue(goal.both and goal.goal=='joint')
        answers = [probes.encode(list(k)) for k in ('AB00C','ABC')]
        with TemporaryDirectory() as tmp:
            run = Path(tmp)/'run'
            r = public_probe.probe(entry,answers,run,self.prefix)
            self.assertEqual((r['selected'],r['reward'],r['heldout']),(0,1,1))
            self.assertEqual([s for s,_ in r['feedback']],['FAIL','PASS','FAIL'])
            diagnostic.audit(r['config'],run,self.prefix,responses=True)

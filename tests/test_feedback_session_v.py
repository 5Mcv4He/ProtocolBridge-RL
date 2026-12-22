from collections import Counter
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research.phase_v import blind_session as blind,diagnostic as lab,public_probe as probe
from research.phase_v import feedback_report as report


class Diagnostic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = lab.register()
        cls.prefix = Path(os.environ['PB_IV']) if 'PB_IV' in os.environ else None

    def entry(self,stem):
        return next(e for e in self.entries.values() if e[0].stem==stem)

    def test_scope(self):
        self.assertEqual(Counter(e[0].stem for e in self.entries.values()),dict(
            compact=22,sensor=12,conflict=64,alarm=6,stream=72,probes=4,program=40,retest=30,clockv4=124))
        compact = {i['config'] for _,i,s,p in blind.short(self.entries)}
        self.assertEqual({r['config'] for r in lab.consume.read(report.DATA/'blind.jsonl')},compact)
        rest = {k:e for k,e in self.entries.items() if e[0].stem not in ('compact','sensor')}
        cases = probe.assignments(rest)
        for group,row in zip(cases,lab.consume.read(report.DATA/'probes.jsonl'),strict=True):
            self.assertEqual([e[1]['config'] for e in group],[r['config'] for r in row['legs']])
            self.assertEqual(len({e[2]['initial'] for e in group}),1)
            self.assertEqual(len({e[2]['spec'] for e in group}),len(group))

    def test_controls_not_launches(self):
        s = report.report()
        p = s['privileged']
        self.assertEqual((p['pairs'],p['sessions'],p['configs'],p['candidates']),(163,406,340,724))
        self.assertEqual((p['draft_differs'],p['first_differs'],p['fixed_both'],p['selected_both']),
                         (2,159,4,163))
        self.assertEqual((p['common_winner'],p['public_terminal_gap']),(6,0))
        self.assertEqual([sum(g[k] for g in s['blind'].values()) for k in ('fixed','selected')],[28,31])
        self.assertEqual(s['paired']['declared'],dict(pairs=16,both_binary=38,final_both=15,
            first_both_before_test=1,retained_first_both=1,all_three=1,
            both_evaluable_before_test=23,final_both_given_evaluable=4))
        self.assertEqual(s['paired']['additional']['final_both'],1)
        h = s['history']
        self.assertEqual([h[k] for k in ('starts','binary','correct','comparable','fixed_some',
                                        'regressed_while_fixing','successful_bytes')],
                         [294,270,179,228,210,53,0])

    def test_protect_operator_keys(self):
        entry = self.entry('clockv4')
        for key in ('task','verifier','bank','condition'):
            with self.assertRaises(ValueError):
                lab.guard(dict(content=entry[2][key]),entry)
        with self.assertRaises(ValueError):
            lab.interact('bad',None,None,panel='unknown')

    def test_no_tool_calls(self):
        def stop(i,body,timeout):
            body.clear()
            r = probe.scripted(i,[])
            r['choices'][0].update(finish_reason='stop')
            return r
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'session'
            r = lab._run(self.entry('conflict'),folder,stop,self.prefix)
            self.assertEqual((r['requests'],r['submitted'],r['first_edit'],r['reward']),(1,False,None,None))
            self.assertTrue(lab.v.read(folder/'api-01.json')['request'])
            with self.assertRaises(FileExistsError):
                lab._run(self.entry('conflict'),folder,stop,self.prefix)

    def test_abort_survives(self):
        def timeout(*args):
            raise TimeoutError
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'trial'
            with self.assertRaises(TimeoutError):
                lab._run(self.entry('sensor'),folder,timeout,self.prefix)
            self.assertEqual(set(lab.v.read(folder/'api-01.json')),{'request','started'})
            self.assertFalse((folder/'summary.json').exists())

    @unittest.skipUnless(os.environ.get('PB_IV'),'requires simulator')
    def test_commit_and_replay(self):
        e = self.entry('conflict')
        cid = e[1]['config']
        answer = probe.control(e)
        def send(i,body,timeout):
            calls = [[('read',dict(file='spec.md')),('read',dict(file='target.sv'))],
                     [('edit',dict(file='target.sv',content=answer)),('test',{})],[('submit',{})]]
            self.assertNotIn(cid,json.dumps(body))
            return probe.scripted(i,calls[i-1])

        with TemporaryDirectory() as tmp,patch.object(lab,'register',return_value=self.entries):
            root = Path(tmp)/'evidence'
            r = lab.interact(cid,root,send,self.prefix)
            self.assertEqual((r['submitted_tests'],r['tokens'],r['heldout']),(['PASS'],None,1))
            result = lab.first_score(cid,root,self.prefix,expected=r['evidence'])
            self.assertFalse(result['prior_test'])
            self.assertEqual(result['first']['terminal']['reward'],1)
            self.assertEqual(result['first']['source'],r['source'])
            with self.assertRaises(ValueError):
                lab.audit(cid,root,self.prefix,expected='bad')
            path = root/'session/candidate-03.sv'
            path.write_text('changed')
            with self.assertRaises(ValueError):
                lab.audit(cid,root,self.prefix)
            lab.v.save(root/'summary.json',dict(r,evidence=lab.evidence(root)))
            with self.assertRaises(ValueError):
                lab.audit(cid,root,self.prefix)

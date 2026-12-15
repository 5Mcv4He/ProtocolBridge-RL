from pathlib import Path
import tempfile
import unittest

from task_families.spmi_scoreboard_v1.score import audit, parse, schedule
from task_families.spmi_scoreboard_v1.gate import controls
from verification_resources.spmi_capture_v1.readback import ledger, observations
from task_families.legacy_repair_v1 import handoff, combined


class Readback(unittest.TestCase):
    def test_unknown_and_overwrite(self):
        events = [(True,2,5,[0]), (False,1,4,[10,11]), (False,1,5,[20]), (True,1,4,[10,20])]
        rows,_ = ledger(events)
        bank = schedule(rows)
        self.assertEqual(bank[1][-3:],(255,False,0))
        self.assertEqual(len(bank),9)
        self.assertEqual(sum(v[-1] for v in bank),2)
        with self.assertRaises(ValueError):
            ledger(events + [(True,1,5,[11])])
        lines = [f'PB_BYTE {i} {r:x}{t:x}{b:02x}{o:02x}{x:02x} {t:x}{b+o:02x} {int(k)} {e}'
                 for i,(r,t,b,o,x,k,e) in enumerate(bank)] + ['PB_DONE 9']
        self.assertEqual(audit('\n'.join(lines),bank)['reward'],1)
        lines[1] = lines[1][:-1]+'1'
        self.assertEqual(audit('\n'.join(lines),bank)['false_alarms'],1)
        with self.assertRaises(ValueError):
            audit('\n'.join(lines[:-1]),bank)

    def test_no_executable_escape(self):
        for name,role,raw,target in controls():
            if target=='invalid':
                with self.assertRaises(ValueError):
                    parse(raw)
                continue
            self.assertEqual(parse(raw), raw)
            for bad in (raw+b'assign alarm=1;', raw.replace(b'slot',b'tb.slot'),
                        raw.replace(b'alarm',b'alarm /*ignore*/'), raw+b'\x00'):
                with self.assertRaises(ValueError):
                    parse(bad)

    def test_shared_monitor(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def parity(v,n):
                body=format(v,'0%db'%n)
                return body+str(1-body.count('1')%2)
            wire = ''
            trace = []
            for operation,cmd in [('WRITE',0),('READ',32)]:
                start = len(wire)+1
                wire += parity(512+cmd,12)+parity(1,8)
                wire += ('0' if cmd else '')+parity(131,8)+('0' if cmd else '010')
                trace.append(f'|{start}|{len(wire)+1}|RX|x{cmd:x}|EXTENDED_REGISTER_{operation}|x2|0|1|x0(x), x1(0)|1|\'h83|')
            log = 'UVM_ERROR :    0\nUVM_FATAL :    0\n'+''.join(f'PB_DOWN {n} {b}\n' for n,b in enumerate(wire,1))
            (root/'simulation.log').write_text(log)
            text = '\n'.join(trace)
            (root/'master_0.transaction_trace').write_text(text.replace('|RX|','|TX|'))
            (root/'slave_0.transaction_trace').write_text(text)
            copy = root/'master_1.transaction_trace'
            copy.write_text(text)
            self.assertEqual(len(observations(root)),2)
            copy.write_text(text.replace('83','84'))
            with self.assertRaises(ValueError):
                observations(root)
            copy.write_text(text)
            (root/'simulation.log').write_text(log.replace('PB_DOWN 57 0','PB_DOWN 57 1'))
            with self.assertRaises(ValueError):
                observations(root)


class Handoff(unittest.TestCase):
    def test_order_coverage(self):
        lines = []
        for n in range(48):
            a,w = [(1,1),(2,1),(1,2)][n//16]
            x = n%16
            lines.extend([f'PB_A {n} {a}',f'PB_W {n} {w} {x:x}',f'PB_SETUP {n} 3 0 1 {x^15:x} {x:x}',
                          f'PB_WAIT {n} 1 1 {x:x}',f'PB_WAIT {n} 1 1 {x:x}',f'PB_ACCESS {n} 1 1 {x:x}',f'PB_B {n} 0'])
        lines.append('PB_DONE 48')
        self.assertEqual(handoff.inspect('\n'.join(lines),0,15)['reward'],1)
        lines[2] = 'PB_SETUP 0 3 0 1 0 0'
        with self.assertRaises(ValueError):
            handoff.inspect('\n'.join(lines),0,15)

    def test_conjunctive_grading(self):
        pin = dict(role='terminal',source='a',reward=1,compile_seconds=1,simulation_seconds=1)
        full = dict(evaluation_role='terminal',source_sha256='a',reward=1,compile_seconds=1,simulation_seconds=1,
                    verification_complete=True,category='pass',cases=22)
        self.assertEqual(combined.combine('a','terminal',pin,full)['simulation_calls'],23)
        with self.assertRaises(ValueError):
            combined.combine('a','terminal',pin,None)
        with self.assertRaises(ValueError):
            combined.combine('b','terminal',pin,full)
        self.assertEqual(combined.combine('a','terminal',dict(pin,reward=0),None)['reward'],0)
        self.assertIsNone(combined.combine('a','terminal',None,None)['reward'])


class SourceMatchedResults(unittest.TestCase):
    def test_live_strobe_before_after(self):
        from task_families.legacy_repair_v1.task import material, HANDOFF, CHALLENGE, read
        if not HANDOFF.exists():
            self.skipTest('Unqualified handoff')
        meta,_,deps,_ = material()
        self.assertEqual(meta['condition'], 'restricted_repair')
        self.assertIn('task_families/legacy_repair_v1/combined.py', deps)
        old, = read(CHALLENGE)['jobs']
        rows = read(HANDOFF)['jobs']
        new, = [r for r in rows if r['source']==old['source_sha256']]
        self.assertEqual((old['reward'],new['reward'],new['mismatches']),(1,0,48))
        self.assertEqual(len(rows),21)


class Mechanism(unittest.TestCase):
    def test_readback_scope(self):
        from scripts.activity_pool_v3 import _scoreboard, HOME, read
        audit = read(HOME/'scoreboard-sdk.json')
        self.assertEqual(_scoreboard(audit)['file'],'scoreboard.sv')
        for mutation in [dict(model_inference_requests=1), dict(gate='old'),
                         dict(terminal=audit['jobs'][2]), dict(jobs=audit['jobs'][1:])]:
            with self.assertRaises(ValueError):
                _scoreboard(dict(audit,**mutation))

    def test_truth_scope(self):
        from research.readback_truth_v3 import evaluate, read, sha
        from task_families.diagnostics_v3.pool import HOME
        proof = read(HOME/'scoreboard-truth.json')
        self.assertEqual(proof['source'],sha('research/readback_truth_v3.py'))
        self.assertEqual(proof['capture'],sha(HOME/'readback.json'))
        for row in proof['rows'].values():
            self.assertEqual((row['contexts'],row['slots'],row['matching_forms'],row['false_functions']),(8,2,12,0))
        mask = [(1,1,3,1,0,None), (0,1,3,1,6,None), (0,1,3,1,3,6), (1,1,3,1,3,3)]
        self.assertGreater(evaluate(schedule(mask,challenge_unknown=False))['false_functions'],0)
        self.assertEqual(evaluate(schedule(mask))['false_functions'],0)

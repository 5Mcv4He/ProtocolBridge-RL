import unittest
from task_families.diagnostics_v3 import reduction
from task_families.diagnostics_v3.overlap import challenge
from task_families.diagnostics_v3.pool import HOME, query, read
from task_families.serial_assertions_v1.property import parse, schedule, audit, render
from task_families.serial_assertions_v1.gate import controls
from scripts.exchange_reduction_v1 import deletion_only


class Scope(unittest.TestCase):
    def test_matched_pool(self):
        q = list(query())
        self.assertEqual(len(q), 97)
        self.assertEqual(sum(x['status'] == 'qualified' for x in q), 43)
        from research.activity_v3 import replay_selection
        self.assertEqual(replay_selection()['population'],read(HOME/'selection.json')['population'])
        self.assertEqual(read(HOME/'coverage-after.json')['missing'],[])
        for x in query(domain='ahb', fault='global', status='qualified'):
            self.assertIn('global', x['required_faults'])

    def test_larger_window(self):
        z = read(HOME/'gates/a2p_r1_carry_lanes_v1-plan.json')
        self.assertEqual(challenge(z['contract'])['legal_single_requests'], 7175)
        with self.assertRaises(ValueError):
            challenge(dict(z['contract'], size=65540))

    def test_order(self):
        source, initial, minimum, *_ = reduction.origin('N', 'av2-n-02', 8)
        self.assertEqual((len(initial),len(minimum)), (12,4))
        self.assertTrue(deletion_only(initial, minimum))
        self.assertFalse(deletion_only(initial, []))
        self.assertFalse(deletion_only(initial, [minimum[0]] * 2))
        self.assertFalse(deletion_only(initial, minimum[::-1]))
        for name in reduction.CONDITIONS:
            meta, files, _, _ = reduction.material(name)
            self.assertEqual(source['initial'], reduction.sha(reduction.ROOT/'tasks'/meta['task_id']/'workspace/tests.json'))


class Assertion(unittest.TestCase):
    def test_grammar(self):
        for raw in [b'valid |-> $finish', b"valid |-> !^data", b'valid |=> !valid; //',
                    b'valid |-> valid; assert property(1)', b'valid |-> ^data[7:0]',
                    b'clk |-> !valid', b'valid |-> valid\x00', b' '*256+b'valid|->valid']:
            with self.assertRaises(ValueError):
                parse(raw)
        for kind in ('even','odd','pulse'):
            for key, _, code, _ in controls(kind):
                if key != 'extra':
                    self.assertIn(b'assert property', render(parse(code.encode()), [(1,0,0,0)]))

    def test_observation(self):
        frames = [(10,0,0),(20,1,1),(30,1,1)]
        rows,hits,errors = schedule(frames,'pulse')
        self.assertEqual((len(hits),len(errors)), (12,3))
        self.assertEqual(errors, [7,19,31])
        events = []
        for i, row in enumerate(rows):
            events.append('PB_ROW %d %d %d %02x %d'%(i,*row))
            if i in hits:
                events.append(f'PB_HIT {i}')
            if i in errors:
                events.append(f'PB_FAIL {i}')
        events.append('PB_DONE '+str(len(rows)))
        log = '\n'.join(events)
        self.assertEqual(audit(log, frames,'pulse')['reward'], 1)
        self.assertEqual(audit(log.replace('PB_HIT 2\n',''),frames,'pulse')['reward'], 0)
        self.assertEqual(audit(log.replace('PB_FAIL 7\n',''),frames,'pulse')['missed'], 1)
        with self.assertRaises(ValueError):
            audit(log.replace('PB_ROW 6','PB_ROW 5'),frames,'pulse')

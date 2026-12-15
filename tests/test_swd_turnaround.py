import unittest
from copy import deepcopy
from hashlib import sha256

from scripts import activity_pool_v5 as pool
from task_families.serial_assertions_v1 import bank, property as serial
from task_families.swd_turnaround_v1 import gate, challenge, acceptance, task, property as prop


def packets():
    # No vendor files or private partition needed to challenge the pin checker.
    return [[(int(2<=i<=37),int(i==0),(i+n)%2) for i in range(39)] for n in range(16)]


class SWDDirection(unittest.TestCase):
    def test_disjoint_grammar(self):
        self.assertIs(bank.parse,serial.parse)
        self.assertIs(bank.schedule,serial.schedule)
        for sample in (gate.GOOD,gate.OTHER,gate.START):
            prop.parse(sample)
            with self.assertRaises(ValueError):
                serial.parse(sample)
        for sample in [b'',b'valid |-> parity',b'!oe |-> valid',gate.GOOD+b' $finish',
                       gate.GOOD+b' '*200,gate.GOOD+b'\xff',b'1 |=> oe',b'oe |=> #1 oe']:
            with self.assertRaises(ValueError):
                prop.parse(sample)

    def test_independent_gap_check(self):
        rows,hits,failures = prop.schedule(packets(),prop.GOAL)
        due = [i for i,(reset,park,bits,last) in enumerate(rows) if not reset and (park or last)]
        bad = [i+1 for i in due if not rows[i+1][0] and rows[i+1][2]&1]
        self.assertEqual((hits,failures),(due,bad))
        self.assertEqual(sum(rows[i+1][0] for i in due),32)
        for marker in (1,3):
            self.assertEqual(sum(rows[i-1][marker] for i in bad),40)
        verdict = challenge.audit(packets())
        self.assertEqual([verdict[x] for x in ('terms','function_pairs','same_clock','next_clock_on_gaps')],
                         [588,7688,0,1])
        data = packets()
        data[2][38] = (1,0,0)
        with self.assertRaises(ValueError):
            prop.schedule(data,prop.GOAL)

    def test_real_assertion_activity(self):
        rows,due,failures = prop.schedule(packets(),prop.GOAL)
        log = []
        for i,row in enumerate(rows):
            log.append('PB_ROW %d %d %d %02x %d'%(i,*row))
            if i in due:
                log.append(f'PB_HIT {i}')
            if i in failures:
                log.append(f'PB_FAIL {i}')
        log.append(f'PB_DONE {len(rows)}')
        def verify(lines):
            return prop.base.audit('\n'.join(lines),packets(),prop.GOAL)
        self.assertEqual(verify(log)['reward'],1)
        for tag,tick in [('PB_HIT',due[2]),('PB_FAIL',failures[-1])]:
            self.assertEqual(verify([s for s in log if s!=f'{tag} {tick}'])['reward'],0)
        with self.assertRaises(ValueError):
            verify(log[:-1])
        with self.assertRaises(ValueError):
            verify(log[:12]+log[13:])

    def test_source_and_controls(self):
        plan = prop.read(gate.PLAN)
        self.assertEqual(plan,gate.design(plan['selector']))
        self.assertEqual(sha256(prop.capture.instrument()).hexdigest(),prop.read(prop.capture.PLAN)['bench'])
        self.assertEqual(plan['builds'],sum(v is not None for k,r,b,v in gate.controls()))
        if not gate.PROOF.exists():
            self.skipTest('No industrial receipt yet')
        record = prop.read(gate.PROOF)
        gate.qualify(record)
        for field,value in [('actual_hits',0),('missed',1),('checked',2721),
                            ('capture',record['jobs']['public']['capture'])]:
            changed = deepcopy(record)
            changed['jobs']['terminal'][field] = value
            with self.assertRaises(ValueError):
                gate.qualify(changed)

    def test_independent_terminal(self):
        if not task.SDK.exists():
            self.skipTest('No SDK receipt yet')
        meta,deps = task.eligible()
        proof = prop.read(task.SDK)
        proof['terminal'] = proof['jobs'][-1]
        with self.assertRaises(ValueError):
            acceptance.validate(proof)
        self.assertIn(str(task.SDK.relative_to(task.ROOT)),deps)
        with self.assertRaises(ValueError):
            pool.resolve(dict(runtime=task.RUNNER,source_files={},trials=[dict(task_id=task.TASK)]))

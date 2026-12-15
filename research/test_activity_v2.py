"""Negative controls and checks of published evidence. No tool or API calls."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from environment.activity_feedback_v1 import diagnostic
from research.activity_v2 import report
from scripts.activity_pool_v2 import catalog
from scripts.exchange_reduction_v1 import derive, deletion_only
from task_families.diagnostics_v2.batch import HOME, qualify, read
from task_families.diagnostics_v2.pool import query
from verification_resources.uart_active_v1.bank import parse, audit


class ActivityTest(unittest.TestCase):
    def test_archive(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)/'rebuild'
            report(folder)
            for f in (HOME/'results').iterdir():
                if f.is_file():
                    self.assertEqual(f.read_bytes(),(folder/f.name).read_bytes())

    def test_narrow_inputs(self):
        self.assertEqual(parse(b'[0,255]'),[0,255])
        for bad in [b'[]',b'[true]',b'["0"]',b'[-1]',b'[256]',b'[2.0]',b'{}',b'[0,1,2,3,4,5,6,7,8]']:
            with self.assertRaises(ValueError):
                parse(bad)

    def test_uart(self):
        log='\n'.join(read(HOME/'uart-public.json')['markers'])
        self.assertEqual(audit([128,128,1],24,log)['reward'],1)
        for original,replacement in [('PB_STRETCH','MISSED'),('PB_RX','LOST'),('PB_DONE','ABSENT'),
                                      ('UVM_ERROR :    0','UVM_ERROR :    1'),('PB_BIT','FORGED'),
                                      (' 80 80 00',' 80 80 01')]:
            self.assertIn(original,log)
            with self.assertRaises(ValueError):
                audit([128,128,1],24,log.replace(original,replacement,1))
        with self.assertRaises(ValueError):
            audit([128,128,1],64,log)

    def test_scope(self):
        self.assertEqual(len(list(query(status='qualified'))),22)
        self.assertEqual(len(list(catalog(compact=True))),21)
        self.assertEqual(len(list(catalog(domain='uart',verification='vip_sva'))),1)
        self.assertFalse(list(catalog(domain='fifo',fault='ro_write')))
        self.assertFalse(list(catalog(goal='shortest_exchange',fault='no_identity_check')))
        self.assertFalse(list(catalog(base='a2p_r1_zero_small_lanes_v1',fault='global')))

    def test_tamper(self):
        p=HOME/'gates/fifo_checker_d3_v1'
        plan=read(str(p)+'-plan.json')
        original=read(p.with_suffix('.json'))
        for field,value in [('reward',0),('checked',0),('simulation_exit',1),('distinct_signatures',1)]:
            receipt=deepcopy(original)
            receipt['fixed']['jobs'][0][field]=value
            with self.assertRaises(ValueError):
                qualify(plan,receipt)
        receipt=deepcopy(original)
        receipt['reserved']['jobs'].pop()
        with self.assertRaises(ValueError):
            qualify(plan,receipt)
        plan['contract']['depth']=5
        with self.assertRaises(ValueError):
            qualify(plan,original)

    def test_deletion_and_feedback(self):
        src,_,initial,reduced=derive('N','av2-n-02',8)
        self.assertTrue(deletion_only(initial,reduced))
        self.assertFalse(deletion_only(initial,list(reversed(reduced))))
        self.assertFalse(deletion_only(initial,[]))
        self.assertFalse(deletion_only(initial,reduced*2))
        c=read(HOME/'gates/fifo_checker_d3_v1-plan.json')['contract']
        record=read(HOME/'N/results.json')['rows'][2]['grade_audit'][2]
        hint=diagnostic(c,'shortest_exchange',src.read_bytes(),record)
        self.assertTrue(hint['target_diverged'] and hint['correct_checker_accepts'])
        self.assertFalse(hint['minimum_length_met'])
        for field,value in [('source_sha256','0'*64),('evaluation_role','terminal'),
                            ('evaluation_role','heldout'),('checked',1)]:
            with self.assertRaises(ValueError):
                diagnostic(c,'shortest_exchange',src.read_bytes(),dict(record,**{field:value}))

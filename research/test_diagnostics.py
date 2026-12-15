import json
import unittest
from copy import deepcopy
from itertools import product

from task_families.diagnostics_v1.objects import LEGAL, controls, parse, predict, rtl
from task_families.diagnostics_v1.oracle import witness, score, audit, validate
from task_families.diagnostics_v1.generate import CAMPAIGN, material, qualify, read
from task_families.diagnostics_v1.selection import baskets


class Diagnostics(unittest.TestCase):
    cohort=read(CAMPAIGN/'selection.json')
    objects=cohort['objects']
    bridge,plain,mixed,fifo=objects.values()

    def test_selection(self):
        for mapping,collision in product([False,True],repeat=2):
            plan=baskets(self.objects,mapping,collision)
            self.assertEqual(len(set(plan['failure_guided'])),6)
            self.assertEqual(len(set(plan['failure_guided'])-set(plan['coverage'])),mapping+2*collision)
            if mapping and collision:
                self.assertEqual(json.loads(json.dumps(plan['failure_guided'])),self.cohort['failure_guided'])

    def test_mapping(self):
        self.assertEqual(predict(self.bridge,[[16383,1],[16384,2]],'direct'),(8,67))
        for raw in (b'[[16383,2]]',b'[[16380,true]]',b'[]',b'[[16440,4]]',b'[[16380,4,5]]'):
            with self.assertRaises(ValueError):
                parse(self.bridge,raw)
        with self.assertRaises(ValueError):
            validate(dict(self.bridge,transfer_bytes=[4]),'detect')

    def test_collision_and_empty(self):
        c=self.plain
        # Byte 0 keeps its reset value. Reversal and ignoring enables
        # both clear the high byte. Only the third mutant alters byte 1.
        rows=[[44,3,221]]
        obs=[predict(c,rows,k) for k in LEGAL+controls(c)]
        self.assertEqual(obs[2],obs[3])
        self.assertEqual(score(c,'detect',rows,obs)['reward'],1)
        self.assertEqual(score(c,'isolate',rows,obs)['reward'],0)
        for bad in (b'[]',b'[[44,16,0]]',b'[[40,3,0]]',b'[[44,1,-1]]',b'[[44,1,0]]'+b' '*1024):
            with self.assertRaises(ValueError):
                parse(c,bad)
        with self.assertRaises(ValueError):
            score(c,'isolate',[],[])

    def test_fifo_boundary(self):
        for depth in (2,3,5):
            c=dict(depth=depth,task_id='fifo_checker_d%d_v1'%depth)
            rows=witness(c,'shortest_exchange')
            self.assertEqual(len(rows),depth+1)
            for sequence,valid in ((rows,1),(rows[1:],0),(rows+[[0,0,0]],0)):
                bank=[predict(c,sequence,k) for k in LEGAL+controls(c)]
                self.assertEqual(score(c,'shortest_exchange',sequence,bank)['reward'],valid)
        self.assertEqual(predict(self.fifo,[[2,0,0],[0,0,0],[4,0,0]],'direct'),(1,1,0))

    def test_log_must_match_pins(self):
        c=self.fifo
        rows=[[0,0,0]]
        lines=['PB_OBS 0 %d 00000000'%i for i in range(6)]+['PB_DONE 1 6']
        text='\n'.join(lines)
        self.assertEqual(audit(c,'isolate',rows,text)['reward'],0)
        for broken in [text+chr(10)+text,text.replace('00000000','xxxxxxxx'),
                       text.replace('0 0 00000000','0 0 00000001'),text[:-1],text+'\nFatal']:
            with self.assertRaises(ValueError):
                audit(c,'isolate',rows,broken)

    def test_frozen_receipts(self):
        for base,goal in self.cohort['failure_guided']:
            meta,files,_,plan=material(base,goal)
            original=read(CAMPAIGN/'gates'/(base+'.json'))
            for field,value in [('reward',0),('compile_exit',1),('checked',0),('verification_complete',False)]:
                changed=deepcopy(original)
                changed['jobs'][0][field]=value
                with self.assertRaises(ValueError):
                    qualify(plan,changed)
            with self.assertRaises(ValueError):
                qualify(plan,dict(jobs=original['jobs'][:-1]))
            self.assertEqual(meta['base_task_id'],base)

    def test_input_prototype(self):
        from hashlib import sha256
        from environment.diagnostic_input_v1 import hint
        def rejected(raw):
            return dict(schema='diagnostic-grade-v1',evaluation_role='public',
                        category='invalid_submission',reward=None,verification_complete=False,
                        source_sha256=sha256(raw).hexdigest())
        raw=b'[[16380,4],[16414,4]]'
        self.assertEqual(hint(self.bridge,raw,rejected(raw)),dict(
            row=2,rule='natural_alignment',address=16414,size=4,remainder=2))
        for bad in [dict(evaluation_role='terminal'),dict(evaluation_role='heldout'),
                    dict(source_sha256='x'),dict(reward=1),dict(category='pass')]:
            with self.assertRaises(ValueError):
                hint(self.bridge,raw,dict(rejected(raw),**bad))
        with self.assertRaises(ValueError):
            hint(self.bridge,b'[[16380,4]]',rejected(b'[[16380,4]]'))
        raw=b'[[140,255,255]]'
        self.assertEqual(hint(self.mixed,raw,rejected(raw))['maximum'],15)

    def test_observed_failure_starters(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from scripts.diagnostic_repair_v1 import build
        with TemporaryDirectory() as folder:
            root=Path(folder)
            for r in read(CAMPAIGN/'starters.json')['starters']:
                self.assertEqual(build(r['trial'],r['action'],root/r['trial']),r)
            for t,i in [('01',6),('00',4),('01',1),('01',7)]:
                with self.assertRaises(ValueError):
                    build('act-d-'+t,i,root/'rejected')
            self.assertFalse((root/'rejected').exists())

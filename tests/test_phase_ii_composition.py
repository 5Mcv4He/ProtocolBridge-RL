import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_ii import witness,study,effects
from task_families.uart_spool_v1.generate import TASKS,source,fingerprint,generate


class Composition(unittest.TestCase):
    def test_roles(self):
        gates=study.v.read(study.ROOT/'queue-gates.json')
        self.assertEqual(len(gates),2)
        with TemporaryDirectory() as tmp:
            for c,g in zip(TASKS,gates):
                self.assertEqual(g['task'],c.key)
                self.assertEqual(g['materials'],generate(c,Path(tmp)/c.key))
                bad=fingerprint(source(c,'priority'))
                ok=fingerprint(source(c,shift=True))
                rows=g['controls']
                self.assertEqual([(z['source_sha256'],z['evaluation_role'],z['reward'],z['category'])
                        for z in rows],[(bad,'public',0,'transition_mismatch'),
                                         (ok,'public',1,'pass'),(ok,'terminal',1,'pass')])
                self.assertEqual(len({z['evidence_sha256'] for z in rows}),3)
                self.assertTrue(all(z['compile_exit']==z['simulation_exit']==0 for z in rows))

    def test_real_starts(self):
        results=effects.analyze('spool')
        t=results['total']
        self.assertEqual([t[k] for k in ('n','submitted','binary','first_fail','successes',
                            'repairs','untested','requests','tokens')],[8,8,8,8,2,2,6,112,534332])
        self.assertIsNone(results['omit_group_range'])

    def test_independent_prefixes(self):
        def lines(name):
            return list(map(json.loads,(study.ROOT/name).read_text().splitlines()))
        proofs=lines('queue-prefix.jsonl')
        cases=list(witness.verify(proofs))
        replays=lines('queue-replay.jsonl')
        self.assertEqual(len(cases),12)
        self.assertEqual(cases,[(r['case'],r['task'],r['source']) for r in replays])
        self.assertTrue(all(r['status']=='counterexample' and r['index']<9 for r in replays))
        proofs[1]['sequence']=[]
        with self.assertRaises(ValueError):
            list(witness.verify(proofs))

    def test_sdk_and_direct(self):
        a,b=map(json.loads,(study.ROOT/'sdk-check.jsonl').read_text().splitlines())
        self.assertEqual((a['adapter'],b['adapter']),('direct','sdk'))
        self.assertEqual(b['installed']['plugin'],study.v.sha('environment/native_tools/tools_v5.mjs'))
        self.assertEqual(a['observations'],[None,None,'EDITED','FAIL','EDITED','PASS','SUBMITTED'])
        for key in ('trace','observations','terminal'):
            self.assertEqual(a[key],b[key])

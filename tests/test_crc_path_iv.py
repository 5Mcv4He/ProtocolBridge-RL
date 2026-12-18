"""Use the interrupted edition, not a fabricated submission."""
from pathlib import Path
import json
import os
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless

from research.phase_iv import crc_path, page_path as a, suite
from research.phase_iii import observe


def stable(row):
    return {k:v for k,v in row.items() if not k.endswith('_s')}


class Return(TestCase):
    def test_provenance(self):
        rows = a.v.read(a.ROOT/'page-return-gate.json')
        self.assertEqual(a.audit(rows),207)
        self.assertEqual(len(list(a.interrupted())),5)
        with self.assertRaises(ValueError):
            a.audit(rows[:-1]+[dict(rows[-1],actual='0'*16)])
        pairs = {}
        for s in suite.index('page-path').values():
            pairs.setdefault(s['parent_trial'],[]).append(s)
        self.assertEqual(len(pairs),5)
        for left,right in pairs.values():
            for k in ('limits','initial','condition','feedback','verifier'):
                self.assertEqual(left[k],right[k])
            self.assertNotEqual(left['spec'],right['spec'])

    @skipUnless(os.getenv('PB_IV') and os.getenv('PB_VL'),'Needs Icarus and Verilator prefixes')
    def test_inspect(self):
        stored = list(map(json.loads,a.FILE.read_text().splitlines()))
        for (p,text,name),z in zip(crc_path.sources(),stored,strict=True):
            result = crc_path.inspect(Path(os.environ['PB_IV']),Path(os.environ['PB_VL']),p,text)
            self.assertEqual(stable(dict(result,case=name)),stable(z))

    @skipUnless(os.getenv('PB_IV'),'Needs Icarus prefix')
    def test_controls(self):
        prefix = Path(os.environ['PB_IV'])
        results = []
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'target.sv'
            for p,text,name in a.challenge_cases():
                g = a.Grader(p,prefix)
                path.write_text(text)
                for role in ('public','terminal','heldout'):
                    r = g.evaluate(path,role)
                    self.assertEqual(r['reward'],int(name in a.a.c.LEGAL))
                    results.append(dict(name=name,task=p.name,source=r['source_sha256'],role=role,
                                        bench=r['bench'],vectors=r['vectors'],**r['observation']))
        self.assertEqual(list(map(stable,results)),list(map(stable,a.v.read(a.ROOT/'page-return-gate.json'))))
        for slot in suite.index('page-path').values():
            with TemporaryDirectory() as tmp:
                f = Path(tmp)
                m,files,g,review = suite.materialize('page-path',slot['trial'],f/'problem',prefix)
                s = a.v.start(f,m,files,g.grade,a.v.Limits(**slot['limits']))
                observe.attach(s,slot)
                for name in files:
                    self.assertEqual(s.handle(dict(tool="read",file=name))["file"],name)
                self.assertEqual(s.handle(dict(tool='test'))['status'],'FAIL')
                self.assertEqual(s.handle(dict(tool='edit',content=g.c.program('linear')))['status'],'EDITED')
                self.assertEqual(s.handle(dict(tool='test'))['status'],'PASS')
                self.assertEqual(s.handle(dict(tool='submit'))['status'],'SUBMITTED')
                self.assertEqual(s.finalize(True)['reward'],1)

    @skipUnless(os.getenv('PB_IV'),'Requires Icarus')
    def test_matching_terminal_stimuli(self):
        from research.phase_iv import recheck
        iv = Path(os.environ['PB_IV'])
        rows = a.v.read(a.ROOT/'integration-checks.json')
        self.assertEqual(recheck.audit(rows,iv)['outcomes'],{'counterexample':7,'pass':6})
        altered = [dict(rows[0],result=rows[1]['result']),*rows[1:]]
        with self.assertRaises(ValueError):
            recheck.audit(altered,iv)

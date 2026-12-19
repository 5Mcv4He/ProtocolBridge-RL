import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_iv5 import timing,bounds
from task_families.io_timing_v1 import bank


class Envelope(unittest.TestCase):
    def test_compatible(self):
        p = next(timing.design.targets())
        self.assertEqual(p.limits(),bank.TARGET)
        self.assertEqual(bounds.inspect(p,p.start('reference')),set())
        self.assertEqual(len(bounds.inspect(p,p.start('hold'))),2)
        self.assertIsNone(bounds.inspect(p,'{"a":[1,2],"a":[2,3]}'))

    def test_corner_policy(self):
        for p in timing.design.targets():
            if len(p.modes)>1:
                # Cross-mode mixing is too pessimistic. A later clock is
                # paired with a shorter wire in this concrete second mode.
                bounds_in = [row[0] for row in p.modes]
                mixed = sum(max(getattr(p,k) for p in bounds_in) for k in ('late','longest','second'))
                self.assertGreater(mixed,p.limits()['a'][1])
            for port in 'abyz':
                for half in [0,1]:
                    for step in [-1,1]:
                        limits = p.limits()
                        limits[port][half] += step
                        issue, = bounds.inspect(p,json.dumps(limits))
                        self.assertEqual(issue[1],port)
                        self.assertEqual(issue[2],['hold','setup'][half])
                        self.assertEqual(issue[3]=='unsafe',(step>0)!=(half==1))

    def test_replay(self):
        s = next(timing.panel())
        with TemporaryDirectory() as dest:
            folder = Path(dest)
            m,files,g,recheck = timing.materialize(s,folder)
            src = files[m['deliverable']]
            out = folder/'out'
            result = g.grade(src,out,'terminal')
            self.assertEqual(recheck(g,out,'terminal',result['source_sha256']),result)
            (out/m['deliverable']).write_text('[]')
            with self.assertRaises(ValueError):
                recheck(g,out,'terminal',result['source_sha256'])


class TimingDelivery(unittest.TestCase):
    def test_confirm(self):
        from research.phase_iv5 import bounds,consumer
        from research.phase_iv5.matched import v
        items = list(consumer.read('timing',set()))
        report = bounds.report(items)
        self.assertEqual(report['by_group']['hold']['regressed_bound'],50)
        self.assertEqual(report['by_group']['hold']['valid'],51)
        checks = v.read(consumer.ROOT/'timing-submissions.json')
        self.assertEqual(bounds.confirm_measured(items,checks),12)
        checks[0]['measured']['a'][0] -= 1
        with self.assertRaises(ValueError):
            bounds.confirm_measured(items,checks)

    def test_policy_controls(self):
        import tempfile
        from pathlib import Path
        from research.phase_iv5 import guidance
        slots = list(guidance.panel())
        self.assertEqual(len({s['trial'] for s in slots}),240)
        for p in guidance.timing.design.targets():
            self.assertEqual(guidance.labels(p,p.start('hold')),['y.min','z.min'])
            self.assertEqual(guidance.labels(p,p.start('setup')),['a.max','b.max'])
            self.assertEqual(guidance.labels(p,p.start('reference')),[])
        with tempfile.TemporaryDirectory() as root:
            s = slots[0]
            _,files,_,_ = guidance.materialize(s,Path(root))
            files['spec.md'].write_text('modified')
            with self.assertRaises(ValueError):
                guidance.materialize(s,Path(root))
            with self.assertRaises(ValueError):
                guidance.materialize(dict(s,policy='unsupported'),Path(root))

    def test_guide_audit_callback(self):
        from research.phase_iv5 import suite
        slot = suite.slots('guide')[0]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _,(m,files,g,callback) = suite.bind('guide',slot['trial'],root)
            delivery = files[m['deliverable']]
            receipt = g.grade(delivery,root/'result','public')
            self.assertEqual(receipt,callback(g,root/'result','public',receipt['source_sha256']))

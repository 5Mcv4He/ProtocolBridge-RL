from unittest import TestCase
from task_families.lin_service import contract, logic, generate, controls, verify
from research.phase_iii import service_study as study, service_scope as scope


class ServiceTest(TestCase):
    def test_controls(self):
        self.assertEqual(study.check(),144)
        first,expanded = study.verify_capture()
        self.assertEqual(set(first),{(c.name,'reset') for c in contract.family()} |
                         {('lin_mailbox_0_v1','priority')})
        self.assertFalse(expanded)

    def test_lifecycle(self):
        for c in contract.family():
            groups = set()
            for label in controls.BAD:
                diff = tuple(generate.directed(c,label))
                self.assertTrue(diff)
                self.assertNotIn(diff,groups)
                groups.add(diff)
            self.assertEqual(len(generate.directed(c,'lifecycle')),
                             dict(mailbox=4,reply=1,notify=6)[c.kind])

    def test_bad_grammar(self):
        for c in contract.family():
            good = controls.program(c,'reference').encode()
            for text in [good*2,good+b'initial $finish;',good+b'//',b'',
                         good.replace(b'~reset',b'~~reset'),
                         good.replace(b'~reset',c.outputs[0].encode()),
                         good+b' '*2048,good+b'\x00',good.replace(b'~',b'!')]:
                with self.assertRaises(logic.Invalid):
                    verify.errors(c,text)

    def test_study(self):
        rows = [r for j in (0,1) for r in study.audit(study.ROOT/f'service{j}',
                                                      list(generate.allocation(j)))]
        counts = study.summary(rows)
        self.assertEqual([counts[k] for k in ('success','failure','null')],[24,9,3])
        self.assertEqual(len(set(r['condition'] for r in rows)),36)

    def test_scope(self):
        self.assertEqual(len({(s['condition'],s['arm']) for s in scope.allocation()}),108)
        for c in contract.family():
            x = scope.view(c,controls.program(c,'lifecycle').encode())
            self.assertEqual(set(x),{'index','inputs','observed'})
            self.assertEqual(x['index'],generate.directed(c,'lifecycle')[0])
            self.assertNotEqual(tuple(x['observed'].values()),c.expected(x['inputs'].values()))

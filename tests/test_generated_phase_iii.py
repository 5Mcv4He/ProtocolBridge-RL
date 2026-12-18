from unittest import TestCase
from research.phase_iii import compile_only as compiler, generated_study as g, delivery


class Generation(TestCase):
    def test_compiler_only(self):
        declared = {'vcs':'test'}
        banner = 'Version test_Full64 -- test\n'
        issue = 'Error-[X] candidate.sv\n'
        raw = dict(reward=0,category='compile_error',verification_complete=False,
                   compile=dict(exit_code=1),runs=[])
        audit = dict(status='audited',reward=0,category='compile_error',
                     actual_simulations=0,toolchain=None)
        compiler.confirm(raw,audit,banner+issue,declared)
        for log in (issue,banner+banner+issue,banner.replace('test','alt')+issue,
                    banner+issue+'Error-[X] other.sv',banner+issue+'cannot check out'):
            with self.assertRaises(ValueError):
                compiler.confirm(raw,audit,log,declared)
        for change in [dict(runs=['extra']),dict(compile=dict(exit_code=124)),
                       dict(verification_complete=True)]:
            with self.assertRaises(ValueError):
                compiler.confirm(dict(raw,**change),audit,banner+issue,declared)

    def test_interruption(self):
        slot = g.design.allocation()[5]
        for change in ('initial','delivered','submission','time','role'):
            d = g.v.read(g.ROOT/'generated'/(slot['trial']+'.json'))
            if change=='initial':
                d['initial']['spec.md'] += 'x'
            elif change=='delivered':
                d['trace'][-1]['observation_delivered'] = True
            elif change=='submission':
                d['submission'] = ''
            elif change=='time':
                d['times']['public-16'] = dict(role='public',seconds=5)
            else:
                next(iter(d['public'].values()))['evaluation_role'] = 'terminal'
            with self.assertRaises(ValueError):
                g.verify(d,slot)

    def test_matrix(self):
        rows = list(g.audit())
        groups = g.compare(rows)['groups']
        self.assertEqual([(x['dispatched'],x['success'],x['null']) for x in groups.values()],
                         [(12,0,1),(16,2,2),(23,1,2)])
        for z in rows:
            d = g.v.read(g.ROOT/'generated'/(z['trial']+'.json'))
            item = delivery.entry('generated',z,d)
            self.assertEqual(item['reviewed'],not z['interrupted'])
            self.assertEqual(item['candidate'],z['reward']==1)

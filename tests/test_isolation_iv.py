from unittest import TestCase

from research.phase_iv import isolation as i


class LeaveOut(TestCase):
    def test_transitive_quarantine(self):
        def sample(name,family,release,text,parents=()):
            task = dict(file='rtl',task=name,keep_together=family)
            row = dict(cohort=name,trial=name,trace=[],candidate=False,source=None,submitted=False)
            return task,row,release,{'spec.md':name,'rtl':text},parents

        rows = [sample('prior-a','legacy','prior','[]\n'),
                sample('earlier','legacy','current','different'),
                sample('intermediate','other','iv','copy',['earlier']),
                sample('pin-scope','pin','iv','[]\n'),
                sample('pin-later','pin','iv','new'),
                sample('pin-child','new-family','iv','child',['pin-later']),
                sample('different-design','sep','iv','separate')]
        summary,items = i.lineage.reconcile(rows)
        result = i.audit(summary,items)
        self.assertEqual(result['series']['pin']['roles'],
                         dict(evaluation=3,quarantine=3,separate=1))
        self.assertEqual(result['bridges'][0]['bytes'],3)
        roles = {r['trial']:r['role'] for r in i.partition(items,'pin')}
        self.assertEqual(roles['intermediate'],'quarantine')
        self.assertEqual(roles['different-design'],'separate')
        with self.assertRaises(ValueError):
            list(i.partition(items,'unknown'))

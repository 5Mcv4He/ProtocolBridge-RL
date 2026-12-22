from collections import Counter
from unittest import TestCase

from research.phase_v import capture_results as study, registry, transport_stop


class CaptureArchive(TestCase):
    def test_interrupted_request_binding(self):
        for suffix, count in (('05',1),('16',8)):
            case = registry.trace('capture-v1-w1-'+suffix,latest='capture')
            row,doc = case['record'],case['transcript']
            self.assertFalse(row['reviewed'] or row['submitted'])
            self.assertIsNone(row['reward'])
            seen = set()
            transport_stop.replay(doc,doc['slot'],seen)
            self.assertEqual(len(seen),count)
            doc['interruption']['request'] = '0'*64
            with self.assertRaisesRegex(ValueError,'Unbound dispatch'):
                transport_stop.replay(doc,doc['slot'],set())

    def test_extended_index(self):
        old = {r['trial']:r for r in registry.query()}
        current = list(registry.query(latest='capture'))
        self.assertEqual(len(old),6049)
        self.assertEqual([r for r in current if r['trial'] in old],list(old.values()))
        added = [r for r in current if r['trial'] not in old]
        self.assertEqual(Counter(r['reward'] for r in added),{1:19,0:70,None:19})
        self.assertEqual(Counter(Counter(r['config'] for r in added).values()),{3:36})
        self.assertFalse(any(r['outside_panels'] for r in added))
        pairs = list(study.table('paired'))
        self.assertCountEqual([t for p in pairs for t in p['trials']],[r['trial'] for r in added])
        sims = {r['trial'] for r in study.table('vcs')
                if r['stage']=='terminal' and r.get('run_exit')==0}
        self.assertNotIn('capture-v1-w1-13',sims)
        self.assertEqual(sims,{r['trial'] for r in added if r['industrial_check']})
        self.assertTrue(all(r['trial'] in sims for r in added if r['reward']==1))

    def test_evidence(self):
        rows = {r['trial']:r for r in study.table('replay')}
        weak = rows['capture-v1-w2-09']
        self.assertEqual(weak['aligned']['observation']['status'],'pass')
        self.assertEqual(weak['observation']['index'],41)
        self.assertEqual(weak['assigned'],0)
        self.assertTrue(all(r['alternate']==0 for r in rows.values() if r['assigned']==1))
        original = {r['id']:r['remaining'] for r in study.table('requirements')}
        self.assertEqual(len(original),91)
        self.assertEqual({r['id']:r['prior'] for r in study.table('scope')},
                         {k:sorted(v) for k,v in original.items()})

    def test_merged_accounting(self):
        data = registry.report(latest='capture')
        cost = data['resources']
        self.assertEqual(cost['dispatches'],cost['requests']+2)
        self.assertEqual(data['stage']['requests'],53332)
        self.assertEqual(data['stage']['complete'],6151)
        ind = data['industry']
        self.assertEqual(ind['capture_controls_separate']['jobs'],48)
        self.assertEqual(ind['checked'],693)
        vcs,sim = (ind['tools'][k] for k in ('VCS','simv'))
        self.assertEqual(vcs['jobs']-sim['jobs'],vcs['nonzero_exit'])

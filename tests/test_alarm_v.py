from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import alarm_assessment as audit,containment,snapshots


class Monitor(unittest.TestCase):
    def test_version(self):
        s,report = snapshots.MONITOR.validate()
        old = snapshots.PAIRED.validate()[1]
        self.assertEqual(report['overall']['launches']-old['overall']['launches'],18)
        self.assertEqual(report['axes']['study_role']['diagnostic']['launches'],246)
        self.assertEqual(report['moves'],old['moves'])
        self.assertEqual(s['remaining'],snapshots.PAIRED.validate()[0]['remaining'])
        self.assertEqual(containment.metadata(snapshots.MONITOR)['root'],snapshots.MONITOR.current)

    def test_same_start_distinct_rules(self):
        bank = audit.entry.ALARM
        tasks = list(bank.catalog())
        self.assertEqual(len({s['initial'] for _,s,_ in tasks}),2)
        self.assertEqual(len({s['spec'] for _,s,_ in tasks}),6)
        with TemporaryDirectory() as tmp:
            for i,s,case in tasks:
                root = Path(tmp)/i['config']
                with self.assertRaises(ValueError):
                    bank.bind(dict(s,initial='changed'),root)
                _,files,_,_ = bank.bind(s,root)
                self.assertEqual(files['spec.md'].read_text(),case.spec())
                self.assertEqual(audit.digest(files['target.sv']),s['initial'])

    def test_counterfactual(self):
        rows = list(audit.entry.consume.authenticated(snapshots.MONITOR.directory/'crossed.jsonl',
                    '1e69892ae541e3ae30ef3cc7cde6390cf1d4b3d30e4635aec5431852aaf6b082'))
        trials = {r['trial']:r for _,r,_ in audit.decisions()}
        self.assertEqual(set(trials),{x['trial'] for x in rows})
        self.assertEqual(Counter(x['reward'] for x in rows),{0:9,1:6,None:3})
        for row in rows:
            r = trials[row['trial']]
            self.assertEqual((row['reward'],row['source']),(r['reward'],r['source']))
            self.assertEqual(set(row['checks']),set(audit.entry.tasks.LEVELS) if r['submitted'] else set())
            for level,checks in row['checks'].items():
                self.assertEqual(checks,dict.fromkeys(['terminal','heldout'],r['reward'] if level==row['rule'] else 0))

    def test_physical_binding(self):
        report, = audit.entry.consume.authenticated(snapshots.MONITOR.directory/'industry.jsonl',
                    '609e7f72daf0d3fe70eec9c8fd235d5bb9374f615f50c0a2877f6aa576e3a1be')
        self.assertEqual(report['panels'],audit.PANELS)
        self.assertEqual(report['trial_bound'],302)
        for name in audit.PANELS:
            self.assertTrue(list(audit.panel(name)))
        rec = next(iter(audit.panel('scores-vcs')))
        source = {k:rec[k] for k in ('delivery','control','bench','vectors','expect')}
        jobs = [(source,None,None)]
        audit.match(jobs,[rec])
        for key in source:
            with self.assertRaises(ValueError):
                audit.match(jobs,[dict(rec,**{key:None})])
        with self.assertRaises(ValueError):
            audit.match(jobs,[])

    def test_local_pass_is_not_terminal(self):
        from research.phase_v import alarm_windows as w,alarm_transfer as t
        result = list(audit.entry.consume.authenticated(snapshots.MONITOR.directory/'windows.jsonl',
                      '1c912f9a794506d9c53480be4a00eb4847346b95bd1b155e13c0a0d6b27475c2'))
        h, = (r for r in result if r['trial']==t.TRIAL)
        self.assertEqual(h['source'],t.SOURCE)
        self.assertEqual(h['reward'],0)
        self.assertEqual(sum(u['inputs'] for u in h['stats']),6144)
        self.assertEqual(sum(u['wrong_after'] for u in h['stats']),0)
        self.assertEqual(w.errors('0x1','first','reset'),{1})
        self.assertEqual(w.errors('0x1','first','release'),{1,2})
        self.assertEqual(w.errors('0'*257,'cancel','release'),{256})
        rows = audit.entry.consume.authenticated(snapshots.MONITOR.directory/'transfer.jsonl',
                     '3a5f8aafd41871c4b75f77294aa2befb01c57d89deef69d21833b1a1c62bdaff')
        for (name,case,src),r in zip(t.variants(),rows,strict=True):
            self.assertEqual(r['source'],audit.sim.fingerprint(src))
            self.assertEqual(set(r['checks'].values()),{int(name in ('local','edit7'))})
            self.assertEqual(bool(r['failed']),name.startswith('edit') and name!='edit7')
        with self.assertRaises(ValueError):
            t.repair('different',7)

    def test_blind_patch_does_not_use_spec(self):
        from research.phase_v import alarm_blind as blind
        rows = list(audit.entry.consume.authenticated(snapshots.MONITOR.directory/'blind.jsonl',
                    '6af7d89d2d965c53040584fb9c356400e68876aaaaa469cb29761bf6068457b2'))
        starts = {r['initial']:s for r,_,s in blind.tasks.panel().values()}
        self.assertEqual({(r['initial'],r['flags_only']) for r in rows},
                         {(s,flag) for s in starts for flag in (False,True)})
        self.assertEqual(len(rows),12)
        for r in rows:
            s = starts[r['initial']]
            self.assertEqual(r['initial_sha256'],audit.sim.fingerprint(s))
            self.assertEqual(r['output'],audit.sim.fingerprint(blind.patch(s,r['flags_only'])))
            hit = 'reset' if r['flags_only'] else 'strict'
            self.assertEqual(r['scores'],{k:[int(k==hit)]*2 for k in blind.tasks.LEVELS})
            with self.assertRaises(ValueError):
                blind.patch(s+"\nbad = 1'b0;",True)

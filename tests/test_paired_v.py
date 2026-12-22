from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import paired_audit as audit,policy_results,maintenance,snapshots,containment
from research.phase_iv6.coverage import read


class Paired(unittest.TestCase):
    def test_receipts(self):
        data = audit.audit()
        self.assertEqual(data, next(read(policy_results.FOLDER/'audit.jsonl')))
        measured = data['maintenance']['measured']
        self.assertEqual((measured['preserve']['success'],measured['change']['success']), (10,1))
        self.assertEqual(measured['both'],1)
        self.assertEqual(data['first_non_read']['review'],{'edit':35,'test':1})

    def test_denominators(self):
        report = policy_results.report()
        self.assertEqual(report['confirmation']['common']['pairs'],24)
        self.assertEqual(report['confirmation']['guided']['pairs'],16)
        self.assertEqual(report['confirmation']['without_priority']['pairs'],8)
        self.assertEqual(report['combined']['shared']['both'],15)
        self.assertEqual(report['combined']['shared']['comparable'],38)
        self.assertEqual(report['combined']['consistent_pairs'],1)
        self.assertEqual(report['combined']['consistent_problems'],27)
        self.assertEqual(report['sample']['files'],43)

    def test_binding(self):
        bank = maintenance.REVIEW
        slots = list(bank.catalog())
        self.assertEqual(len(slots),12)
        self.assertEqual(set(Counter(s['parent_trial'] for i,s,p in slots).values()),{2})
        with TemporaryDirectory() as tmp:
            for i,s,(info,text,src,_) in slots:
                root = Path(tmp)/i['config']
                with self.assertRaises(KeyError):
                    bank.bind(dict(s,spec=info['spec']),root)
                _,files,_,_ = bank.bind(s,root)
                self.assertEqual(files['spec.md'].read_text(),text)
                self.assertEqual(files['target.sv'].read_text(),src)
                self.assertEqual(maintenance.digest(files['target.sv']),s['initial'])
                self.assertEqual(maintenance.digest(files['spec.md']),s['spec'])

    def test_preserve_original(self):
        latest,report = snapshots.PAIRED.validate()
        original = snapshots.CLOSED.validate()[1]
        self.assertEqual(report['overall']['launches'],4243)
        self.assertEqual(report['axes']['study_role']['diagnostic']['launches'],228)
        for field in ('moves','reviewed_extended'):
            self.assertEqual(report[field],original[field])
        self.assertEqual(containment.metadata(snapshots.PAIRED)['root'],report['root'])
        self.assertEqual(containment.metadata(None)['root'],snapshots.release.CURRENT)
        self.assertEqual(latest['new_views']['outside_panels']['records'],62)

    def test_missing_receipt(self):
        folder = policy_results.FOLDER
        rows,initial,sample = [list(read(folder/name)) for name in
                               ('review.jsonl','unchanged.jsonl','review-vcs.jsonl')]
        with self.assertRaises(ValueError):
            audit.inspect(rows,initial,sample[:-1])
        sample[0]['delivery'] = sample[1]['delivery']
        with self.assertRaises(ValueError):
            audit.inspect(rows,initial,sample)

    def test_alarm_mechanism(self):
        folder = policy_results.FOLDER
        bind = snapshots.consume.authenticated
        frozen = list(bind(folder/'alarms.jsonl',
                    'aa9cbc84b992dcd3126fc0559e4c4bc0c27441f4bbec5201ac97e4005e0fa4fc'))
        REG = 'ac62f6cef37dd4412ef9221fdb4b6d1cf8e4b40bca4a0ec6b11a5835a077099e'
        all_checks = list(bind(folder/'regression.jsonl',REG))
        self.assertEqual(len(all_checks),70)
        for panel,sha,rows,n in [
                ('alarm-vcs','b391dea090a5c7546c14f942503170a4dd05a605f7c3b3a55555ecd8faa7cd14',frozen,20),
                ('extended-vcs','aa424b6612b44c26bdeb601eb30ac95a3281133557da84d0996cb0a0ed7902d7',all_checks,27)]:
            jobs = {(x['task'],x['control']):x for x in rows}
            results = list(bind(folder/(panel+'.jsonl'),sha))
            self.assertEqual(len(results),n)
            for r in results:
                info = jobs.pop((r['task'],r['control']))
                self.assertTrue(info.items()<=r.items())
                self.assertEqual((r['run_exit'],r['compile_exit']),(0,0))
                policy_results.study.cf.verify(info,r)
        both = {(r['trial'],r['arm'],r['check_name']):r['expect']['status']=='pass'
                for r in frozen if r['delivery']}
        tasks = {t for t,a,k in both}
        self.assertEqual(len(tasks),24)
        self.assertEqual(sum(not both[t,'original','isolated'] for t in tasks),12)
        self.assertEqual(sum(not both[t,'original','terminal'] and all(v for (name,a,k),v in both.items()
                             if name==t and a=='compare') for t in tasks),5)

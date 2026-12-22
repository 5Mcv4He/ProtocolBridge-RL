import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_iv6.coverage import freeze
from research.phase_v import production_results as study, production_wave as wave
from research.phase_v import production_review as review


class ProductionRerun(unittest.TestCase):
    def test_exhaustive_required_pairs(self):
        entries = wave.index()
        self.assertEqual(len(entries),70)
        with TemporaryDirectory() as tmp:
            self.assertEqual(freeze(Path(tmp)/'enrollment',wave.schedule(entries)),study.PLAN)
        for bank,item,s,p in entries.values():
            _,pairs,classes,length = review.obligations(p)
            if classes is None:
                self.assertEqual((p.limit,set(p.pairs)),(length,pairs))
            else:
                self.assertEqual(p.classes,classes)
                self.assertEqual(set(p.diagnosis[2]),pairs)
                self.assertEqual(len(p.answers[0]),length)

    def test_order_and_duplicates(self):
        self.assertTrue(review.subsequence([1,2,1],[1,2,2,1]))
        self.assertFalse(review.subsequence([1,2,1],[1,1,2]))
        self.assertFalse(review.subsequence([1,1],[1]))

    def test_shrink_vs_enumeration(self):
        for job in review.design.objects():
            base = review.search.solutions(job.model,job.pairs)[0]
            extended = base+base[:1] if job.model is review.design.memory else base+('N',)
            r = review.reduction(job,json.dumps(extended))
            self.assertEqual(r['status'],'deletion')
            self.assertEqual(len(base),r['length'])
            s = json.dumps([extended[i] for i in r['keep']])
            self.assertEqual(review.inspect(job,s)['reward'],1)
            self.assertEqual(review.inspect(job,json.dumps(extended))['reward'],0)

    def test_submitted_non_membership(self):
        for p in review.retest.objects():
            self.assertIsNone(review.inspect(p,'[true]')['reward'])
            self.assertEqual(review.reduction(p, json.dumps([[],p.answers[0]])),
                             dict(status='wrong_classes'))
            valid = json.dumps([p.classes,p.answers[0]])
            self.assertEqual(review.inspect(p,valid)['reward'],1)

    def test_overruns(self):
        entries = wave.index()
        pins = study.manifest()
        picked = list(study.compact.select(study.documents(study.DATA,entries,pins),entries))
        self.assertEqual(len(picked),9)
        self.assertEqual(picked,list(study.read(study.DATA/'overruns.jsonl')))
        plans = list(study.compact.schedule(study.compact.index()))
        self.assertEqual(len(plans),54)
        for a,b in zip(plans[::2],plans[1::2],strict=True):
            self.assertEqual(a['slot']['initial'],b['slot']['initial'])
            self.assertNotEqual(a['slot']['spec'],b['slot']['spec'])
            self.assertEqual(a['parent'],b['parent'])
        self.assertEqual(len(list(study.table('paired'))),132)
        self.assertEqual(len(list(study.table('repairs'))),39)

    def test_reject_tampered_session(self):
        entries = wave.index()
        meta = study.manifest()
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for k in ('enrollment','batches'):
                path = study.DATA/(k+'.jsonl')
                (folder/path.name).write_bytes(path.read_bytes())
            b = next(study.read(folder/'batches.jsonl'))['batch']
            subdir = folder/'sessions'/b
            subdir.mkdir(parents=True)
            path = study.DATA/'sessions'/b
            (subdir/'seal.json').write_bytes((path/'seal.json').read_bytes())
            (subdir/'records.jsonl').write_bytes((path/'records.jsonl').read_bytes()+b' ')
            with self.assertRaises(ValueError):
                next(study.documents(folder,entries,meta))

    def test_isolate_wrong_hypotheses(self):
        from research.phase_v import production_diagnosis as research
        groups = [['a','b'],['c']]
        for actual,kind in [(groups,'correct'),([['a'],['b'],['c']],'partition'),
                            ([['a','z']],'extra_and_missing'),(groups[::-1],'order'),
                            (groups+[['z']],'extra'),(groups[:1],'missing')]:
            self.assertEqual(research.classify(actual,groups),kind)
        data = list(research.examine(study.DATA,study.manifest(),wave))
        self.assertEqual(dict(research.tally(data)['membership']),
                         dict(unscored=37,extra=44,extra_and_missing=7,missing=2))

    def test_assisted_tasks_require_a_program(self):
        from research.phase_v import production_support as support
        entries = support.index()
        self.assertEqual(len(entries),52)
        with TemporaryDirectory() as tmp:
            self.assertEqual(freeze(Path(tmp)/'plan',support.schedule(entries)),study.SUPPORT_PLAN)
        for bank,item,slot,p in entries.values():
            self.assertEqual(review.inspect(p,json.dumps([p.classes,[]]))['reward'],0)
            self.assertEqual(review.inspect(p,json.dumps([p.classes,p.answers[0]]))['reward'],1)

    def test_frozen_diagnostics(self):
        from research.phase_v import production_diagnosis as research
        counts = {}
        for folder,pins,module in ((study.DATA,study.manifest(),wave),
                                   (research.ROOT,research.manifest(),study.support)):
            entries = module.index()
            for j,d in study.documents(folder,entries,pins,module):
                p = entries[j['config']][3]
                if not isinstance(p,research.support.Log) or d['audit']['reward'] is None:
                    continue
                groups,_ = p.parse(d['submission'].encode())
                name = getattr(p,'aid','baseline')
                counts[name] = counts.get(name,0)+int(sum(map(len,groups))==len(p.model.FAULTS))
        self.assertEqual(counts,dict(table=36,groups=2,baseline=41))
        stats = next(research.table('summary'))
        self.assertEqual(stats['contrasts'],dict(groups=6,neither=72))
        self.assertEqual(len(list(research.table('diagnostics'))),246)
        self.assertEqual(len(list(research.table('pairs'))),78)
        self.assertEqual(stats['combined']['n'],420)
        self.assertEqual(next(research.table('integration'))['census']['stage'],5515)

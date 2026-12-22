import unittest
from collections import Counter
from research.phase_v import contrast_entry as entry,contrast_results as results
from research.phase_v.contrast_fixed import FULL
from research.phase_v.contrast_order import LAST


class ComparativeStimulus(unittest.TestCase):
    def test_manifest(self):
        entry.audit()
        bank = list(entry.ALL.catalog())
        self.assertEqual(Counter(p.mode for i,s,p in bank),dict(locate=31,generate=31,reduce=18))
        self.assertEqual(len({i['key'] for i,s,p in bank}),80)
        first = [entry.blind(pair)['heuristics']['first'] for pair in entry.design.pairs()]
        self.assertEqual(sum(r['neutral'] for r in first),31)
        self.assertEqual(sum(r['qualified'] for r in first),2)

    def test_answers_and_changes(self):
        for _,slot,job in FULL.catalog():
            answer = entry.design.example(job.parent)
            raw = entry.design.compact(answer)
            self.assertEqual(results.reduced(job,raw)[0]['error'],'Fields')
            self.assertTrue(results.carried(job,raw)['if_removed']['solves'])
            del answer['rows']
            self.assertTrue(results.reduced(job,entry.design.compact(answer))[0]['solves'])
            for value in (answer,dict(answer,a=answer['b'])):
                self.assertEqual(results.trace_lint.check(job.spec(),entry.design.compact(value).encode()),
                                 'VALID_FORMAT_ONLY')
            bad = dict(answer,a=answer['b'])
            self.assertFalse(results.reduced(job,entry.design.compact(bad))[0]['solves'])
            self.assertEqual(results.reduced(job,'{"pin":"a","pin":"b"}')[0]['error'],'Duplicate key')
            bad = dict(answer,clear=[0,'rst',0])
            self.assertIsNotNone(results.reduced(job,entry.design.compact(bad))[0]['error'])

    def test_interventions(self):
        for (_,s,p),(_,t,q) in zip(entry.STUDY.catalog(),results.LONG.catalog(),strict=True):
            self.assertEqual(p,q)
            self.assertEqual(t,dict(s,limits=dict(s['limits'],actions=12,requests=12)))
        for (_,s,p),(_,t,q) in zip(results.FIXED.catalog(),LAST.catalog(),strict=True):
            self.assertEqual(sorted(p.spec().splitlines()),sorted(q.spec().splitlines()))
            self.assertEqual(p.source(),q.source())
            self.assertEqual(s['verifier'],t['verifier'])
            self.assertNotEqual(s['spec'],t['spec'])

    def test_replay(self):
        samples = list(results.collect())
        stats = results.report(samples)
        self.assertEqual(stats['total'],dict(starts=54,submitted=33,passed=1,failed=16,
                         invalid=16,incomplete=21,tokens=1011170,extra_rows=18,solved_draft=0))
        self.assertEqual(stats['order']['extra_rows'],{'True to True':9})
        self.assertEqual(sum(r.get('copied_rows',0) for r,j,t in samples),44)
        lint = [msg for r,_,_ in samples for msg in r.get('lint',[])]
        self.assertEqual(len(lint),44)
        self.assertTrue(all(msg.startswith('Remove rows.') for msg in lint))
        checked = results.recheck(samples,None)
        self.assertEqual(sum(len(r.get('files',{})) for r in checked),17)
        with self.assertRaises(ValueError):
            results.report(samples[:-1]+samples[:1])

    def test_transfer(self):
        from research.phase_v import contrast_shortcuts as controls
        controls.validate()
        rows = list(controls.assay())
        self.assertEqual(len({r['labels'] for r in rows}),21)
        self.assertEqual(sum(bool(r['overlap']) for r in rows),20)
        self.assertEqual(Counter(r['copied']['reward'] for r in rows if r['copied']),{1:18,0:2})
        variants = list(controls.variants())
        self.assertEqual(len({m['problem'] for m,_ in variants}),69)
        self.assertEqual(Counter(m['relation'] for m,_ in variants),dict(original=31,reversed=31,toggle=7))
        for original,answers,variant in controls.panel():
            if variant:
                event,twin,other = variant
                self.assertEqual(twin.given,entry.design.flip(original.given,*event))
                self.assertEqual(twin.spec(),original.spec())
                self.assertTrue(answers and other and answers.isdisjoint(other))

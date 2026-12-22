from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase

from research.phase_v import diagnostic,host_results as study,host_wave as wave,registry


class HostAssertions(TestCase):
    def test_coverage_and_trigger(self):
        for p in wave.host.objects():
            candidate = lambda k: study.delta(p,p.source(k))
            self.assertEqual(candidate('direct')['signature'],candidate('rewrite')['signature'])
            self.assertEqual(candidate('reference')['signature'],candidate('alternate')['signature'])
            self.assertEqual(candidate('trigger')['assigned']['reward'],0)
            self.assertEqual(candidate('phase')['assigned']['reward'],0)
            self.assertEqual(candidate('compound')['assigned']['reward'],0)
            self.assertEqual(study.delta(p,'invalid')['assigned']['reward'],None)
            with self.assertRaises(ValueError):
                wave.engine.parse(p,(p.positive+'; $finish;').encode())

    def test_start_and_evaluate(self):
        with self.assertRaises(ValueError):
            diagnostic.register(collector=True,host=True)
        entries = diagnostic.register(host=True)
        self.assertEqual(set(entries),set(wave.index()))
        for entry in entries.values():
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                _,files,*_ = diagnostic.binding(entry,root/'input',None)
                bad = diagnostic.grade_file(entry,files['property.sv'])
                self.assertEqual(bad['terminal']['reward'],0)
                out = root/'alternative.sv'
                out.write_text(entry[3].source('alternate'))
                self.assertEqual(diagnostic.grade_file(entry,out)['terminal']['reward'],1)

    def test_real_draws(self):
        rows = list(registry.query(latest=True,study_role='host_assertions'))
        self.assertEqual(len(rows),36)
        self.assertEqual({r['joint'] for r in rows},{'v/collector-v1'})
        self.assertFalse(any(r['outside_panels'] for r in rows))
        self.assertEqual(sum(r['industrial_check'] for r in rows),33)
        for r in rows:
            self.assertEqual(r['industrial_check'],r['reward'] is not None)
        data = next(study.table('summary'))
        self.assertEqual(data['success_signatures'],6)
        self.assertEqual(data['total']['successes'],20)
        for axis in ('syntax','spec'):
            self.assertEqual(data['pairs'][axis]['both_correct'],14)
        self.assertEqual(next(study.table('integration'))['new']['distinct']['label'],19)

    def test_corrupt_claim(self):
        pins = next(study.read(study.ROOT/'release.jsonl'))
        with self.assertRaises(ValueError):
            study.review(dict(pins,vcs='0'*64))
        docs = study.study.documents(study.ROOT,wave.index(),pins,wave)
        j,d = next(docs)
        changed = deepcopy(d)
        changed['submission'] += ' '
        with self.assertRaisesRegex(ValueError,'Incorrect terminal'):
            study.replay(wave.index()[j['config']][3],changed)

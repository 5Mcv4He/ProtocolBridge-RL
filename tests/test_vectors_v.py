import unittest
from task_families.frame_coverage import stimulus as s
from research.phase_v import coverage_gate as gate


class CoverageTest(unittest.TestCase):
    def test_discriminating_trace(self):
        for job in s.objects():
            for label in s.LEGAL+s.FAULTS+('extend',):
                rows = s.parse(job,job.source(label).encode())
                d = s.classify(job,list(s.expand(job,rows)))
                self.assertEqual(d['covered'],label in s.LEGAL)
                if label=='no_gap':
                    self.assertTrue(all(d['events']))
                    self.assertNotIn(None,d['first_differences'])
                    self.assertFalse(d['pauses'])
                if label=='no_conflict':
                    self.assertIn(None,d['first_differences'])
            for raw in [b'',b'0 0 0',b'[[0,0,0,0,2]]',b'[[0,256,1,0,1]]',b'[[0,0,-1,0]]',b'[[true,0,1,0]]',b'[[1.0,0,0,0,1]]',b'\xff',b'['+b'[1,1,1,1],'*28+b'[1,1,1,1]]']:
                with self.assertRaises(ValueError):
                    s.parse(job,raw)

    def test_grouped_inputs(self):
        for info,m,src in gate.grouped():
            self.assertEqual(m[2],sum(p['length'] for p in info['members']))
            self.assertEqual(len(info['members']),5)

    def test_bank_and_source_binding(self):
        from research.phase_v.vector_entry import VECTORS
        from pathlib import Path
        from tempfile import TemporaryDirectory
        jobs = list(VECTORS.catalog())
        self.assertEqual(len(jobs),32)
        with TemporaryDirectory() as root:
            for i,(item,slot,job) in enumerate((jobs[1],jobs[-1])):
                _,files,g,_ = VECTORS.bind(slot,Path(root)/str(i))
                self.assertEqual(set(files),{'spec.md','stimulus.json'})
                self.assertEqual(files['stimulus.json'].read_text(),job.source('extend'))
                from research.phase_ii import intervention as v
                folder = Path(root)/('session'+str(i))
                folder.mkdir()
                session = v.start(folder,dict(task_id=job.name,deliverable='stimulus.json'),files,
                                  g.grade,v.Limits(**slot['limits']))
                self.assertEqual(session.filename,'stimulus.json')
                with self.assertRaises(ValueError):
                    VECTORS.bind(dict(slot,initial='fake'),Path(root)/'bad')

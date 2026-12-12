import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
from environment.native_tools import completed_builds_v1 as m
from environment.frozen_eda_job_v1 import save

class CompletedBuilds(unittest.TestCase):
    def seal(self,p):
        save(p/'completion.json',dict(result_sha256=m.sha(p/'result.json'),evidence_files=m.evidence_files(p)))
    def test_unstopped_unsealed_or_changed_evidence_never_contacts_remote(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(m,'Transport') as transport:
            p=Path(tmp);save(p/'result.json',dict(solver_stop_confirmed=False))
            with self.assertRaisesRegex(ValueError,'Solver stop'):m.prune(p,'unused')
            save(p/'result.json',dict(solver_stop_confirmed=True))
            with self.assertRaisesRegex(ValueError,'Sealed'):m.prune(p,'unused')
            self.seal(p);save(p/'candidate.json',dict(changed=True))
            with self.assertRaisesRegex(ValueError,'evidence changed'):m.prune(p,'unused')
            transport.return_value.remote.assert_not_called()
    def test_no_builds_needs_no_remote_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(m,'Transport') as transport:
            p=Path(tmp);save(p/'result.json',dict(solver_stop_confirmed=True));self.seal(p)
            self.assertEqual(m.prune(p,'unused'),dict(checked=0,removed=0));transport.return_value.remote.assert_not_called()
    def test_wrong_namespace_or_incomplete_job_refused_before_remote(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(m,'Transport') as transport:
            transport.return_value.cfg=dict(remote_root='/test')
            p=Path(tmp);d=p/'session/terminal';d.mkdir(parents=True)
            save(p/'result.json',dict(solver_stop_confirmed=True));save(d/'deployment.json',dict(release='/unrelated'))
            self.seal(p)
            with self.assertRaisesRegex(ValueError,'namespace'):m.prune(p,'unused')
            save(d/'deployment.json',dict(release='/test/engineering-job-'+'a'*32));save(d/'job.json',dict(status='running',exit_code=None));self.seal(p)
            with self.assertRaisesRegex(ValueError,'successful grader'):m.prune(p,'unused')
            transport.return_value.remote.assert_not_called()

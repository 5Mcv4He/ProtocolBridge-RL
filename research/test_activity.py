import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from environment import probe_count_v1 as feedback
from environment.artifact_task.session_v4 import sha
from task_families.register_probes_v1 import generate as bank


class Count(unittest.TestCase):
    def test_whitelist(self):
        sample = dict(schema='apb-probes-grade-v1',evaluation_role='public',goal='isolate',
                      source_sha256='x',verification_complete=True,distinct_signatures=3,
                      detected=4,secret='never',reward=0)
        self.assertEqual(feedback.project(sample,'x'),dict(distinct_readback_sequences=3))
        for fields in [dict(evaluation_role='terminal'),dict(evaluation_role='heldout'),
                       dict(source_sha256='z'),dict(verification_complete=False),dict(goal='detect'),
                       dict(distinct_signatures=True),dict(distinct_signatures=6),dict(distinct_signatures=5)]:
            with self.assertRaises(ValueError):
                feedback.project(dict(sample,**fields),'x')

    def test_only_count_changes(self):
        folder=bank.ROOT/'tasks/sc1_isolate_v1'
        for trial in ('sc1-b-01','sc1-b-02'):
            root=bank.ROOT/'experiments/semantic-calibration-v1'
            rec,=[r for r in bank.read(root/'probe-review.json')['events']
                  if r['trial']==trial and r['role']=='terminal']
            source=(root/'probe-results/exchange'/trial/'artifacts'/(rec['source_sha256']+'.json')).read_bytes()
            with TemporaryDirectory() as tmp:
                work=Path(tmp)
                (work/'tests.json').write_bytes(source)
                def grade(src,out,role):
                    return dict(schema='apb-probes-grade-v1',evaluation_role=role,goal='isolate',
                                source_sha256=sha(src),verification_complete=True,
                                distinct_signatures=rec['signatures'],category=rec['category'],
                                reward=int(rec['signatures']==5))
                args=[bank.read(folder/'task.json'),work]
                a=feedback.Base(*args,work/'a',grade).handle({'tool':'test'})
                b=feedback.CountSession(*args,work/'b',grade).handle({'tool':'test'})
                self.assertEqual(b,dict(a,distinct_readback_sequences=rec['signatures']))

    def test_read_edit_reject_retest_submit(self):
        from environment.probe_count_v2 import CountSession
        folder=bank.ROOT/'tasks/sc1_isolate_v1'
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'spec.md').write_bytes((folder/'spec.md').read_bytes())
            (root/'tests.json').write_text('[]')
            def grade(src,out,role):
                return dict(schema='apb-probes-grade-v1',evaluation_role=role,goal='isolate',
                            source_sha256=sha(src),verification_complete=True,
                            distinct_signatures=4,category='insufficient_detection',reward=0)
            task=bank.read(folder/'task.json')
            first=dict(tool='read',file='spec.md')
            with self.assertRaises(KeyError):
                feedback.CountSession(task,root,root/'old',grade).handle(first)
            s=CountSession(task,root,root/'new',grade,max_tests=1)
            self.assertEqual(s.handle(first),dict(file='spec.md',content=(folder/'spec.md').read_text()))
            self.assertEqual(s.handle(dict(tool='read',file='tests.json'))['content'],'[]')
            self.assertEqual(s.handle(dict(tool='edit',content='[[1,1,1,1]]'))['status'],'EDITED')
            self.assertEqual(s.handle(dict(tool='test'))['distinct_readback_sequences'],4)
            self.assertNotIn('distinct_readback_sequences',s.handle(dict(tool='test')))
            self.assertEqual(s.handle(dict(tool='submit'))['status'],'SUBMITTED')
            self.assertEqual(s.handle(first)['reason'],'episode_closed')

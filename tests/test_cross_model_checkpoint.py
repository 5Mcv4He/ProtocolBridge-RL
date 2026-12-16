import copy
from pathlib import Path
import tempfile
import unittest

from research import cross_model_checkpoint as cp, cross_model_resume as resume
from research.cross_model_v1.episode import read
from research.cross_model_v1.transport import digest


class PairedCheckpoint(unittest.TestCase):
    data=cp.HOME/'paired-study'

    def test_replay_and_denominators(self):
        result=cp.verify(self.data,4)
        self.assertEqual((result['records'],result['available_tool_trajectories']),(411,366))
        self.assertEqual(result['interrupted'],1)
        self.assertEqual(result['summary']['paired_binary_slots'],1)
        self.assertEqual(result['summary']['pairs']['pass/pass'],1)
        self.assertEqual(result['summary']['pairs']['fail/unresolved'],1)
        self.assertEqual(result['summary']['providers']['qwen']['binary'],1)
        self.assertEqual(result['summary']['providers']['qwen']['success_per_attempt'],0.5)

    def test_no_selection_of_completed_only(self):
        manifest=read(self.data/'manifest-0004.json')
        del manifest['files'][next(iter(manifest['files']))]
        with self.assertRaises(ValueError):
            cp.analyze(self.data,manifest)

    def test_timeout_has_no_submission_or_delivered_feedback(self):
        entries,m=cp.campaign.inventory(cp.HOME/'registry')
        slot=m[1]
        row=read(self.data/'interruptions'/(slot['trial']+'.json'))
        for field in ('submitted','delivered','identity','reward','request'):
            changed=copy.deepcopy(row)
            if field=='delivered':
                changed['trace'][-1]['observation_delivered']=True
            elif field=='identity':
                changed['candidate']='0'*64
            elif field=='request':
                changed['requests'][-1]['request']='0'*64
            else:
                changed[field]=True if field=='submitted' else 0
            with self.assertRaises(ValueError):
                cp.interrupted(changed,slot,entries[slot['condition']])

    def test_resume_must_match_raw_and_order(self):
        slots=[dict(trial=k) for k in ('one','two','three')]
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            d=root/'one'
            d.mkdir()
            raw=d/'record.json'
            raw.write_text('{}')
            receipt={'one':digest(cp.campaign.evidence_files(d))}
            self.assertEqual(resume.next_slot(root,slots,'abc',receipt),slots[1])
            with self.assertRaises(ValueError):
                resume.next_slot(root,slots,'abc',{})
            (root/'three').mkdir()
            with self.assertRaises(ValueError):
                resume.next_slot(root,slots,'abc',receipt)
            (root/'three').rmdir()
            raw.write_text('{"changed":true}')
            with self.assertRaises(ValueError):
                resume.next_slot(root,slots,'abc',receipt)

    def test_cost_does_not_impute_zero_or_duplicate(self):
        self.assertEqual(cp.grade_cost({}),dict(compile=[],simulation=[]))
        g=dict(schema='ahb-independent-grade-v1',compile=dict(exit_code=0,wall_seconds=1),
               runs=[dict(execution=dict(exit_code=0,wall_seconds=2))])
        self.assertEqual(cp.grade_cost(g),dict(compile=[1],simulation=[2]))
        g.update(compile_seconds=1)
        self.assertEqual(cp.grade_cost(g)['compile'],[1])

    def test_same_final_outcome_different_trajectories(self):
        results=cp.verify(self.data,8)['results']
        runs={r['provider']:r for r in results.values() if r['task']=='diag_isolate_apb_register_mixed_v1'}
        self.assertEqual([r['reward'] for r in runs.values()],[1,1])
        self.assertTrue(runs['deepseek']['verified_repair'])
        self.assertTrue(runs['deepseek']['regression'])
        self.assertTrue(runs['qwen']['submitted_untested'])
        self.assertFalse(runs['qwen']['verified_repair'])
        self.assertEqual(runs['qwen']['changes']['unchanged'],1)

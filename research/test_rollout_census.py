import unittest

from research.rollout_census import project, summarize


class NativeCensus(unittest.TestCase):
    def setUp(self):
        self.plan = dict(schema='fixture',trials=[dict(trial_id='x',task_id='a')],source_files={},
                         max_tests=2,max_actions=20,max_requests=20)
        self.row = dict(episode_id='z',task_id='a',schema='test',initial_prompt='test',
                        model_requests=[dict(allowed=True,response_received=True)]*3,
                        native_calls=[dict(action_index=i,model_receipt_confirmed=i<4) for i in range(1,5)],
                        audit=dict(accepted=True,submitted=True,model_responses=3,generated_calls=4,
                                   executed_operations=4,observations_in_completed_model_requests=3),
                        resources=dict(actions=4,public_test_calls=1,tokens=200),
                        task_inputs={},final_submission=dict(sha256='b'),
                        terminal_summary=dict(source_sha256='b',reward=1,verification_complete=True),
                        outcome=dict(submitted=True,reward=1,valid_submission=True),
                        tool_events=[dict(action_index=i,executed=True,action=dict(tool=tool,content_artifact=dict(sha256=h)),
                                          observation=dict(status=status,source_sha256=h),observation_delivered=True)
                                     for i,(tool,status,h) in enumerate([('edit','EDITED','a'),('test','FAIL','a'),
                                                                         ('edit','EDITED','b'),('submit','SUBMITTED','b')],1)])

    def test_no_inferred_retest(self):
        result = project(self.row,'m',self.plan)
        self.assertIn('review_terminal_fix',result['uses'])
        self.assertNotIn('review_public_fix',result['uses'])
        self.assertEqual(result['final_public'],[])
        self.assertFalse(result['actions'][-1]['received'])
        with self.assertRaises(ValueError):
            summarize([result,result])

    def test_no_receipt_no_fix(self):
        self.row['native_calls'][1]['model_receipt_confirmed'] = False
        self.row['audit']['observations_in_completed_model_requests'] -= 1
        self.assertNotIn('review_terminal_fix',project(self.row,'m',self.plan)['uses'])

    def test_no_misbound_or_incomplete_success(self):
        for k,v in [('source_sha256','a'),('verification_complete',False)]:
            with self.subTest(field=k),self.assertRaises(ValueError):
                project(dict(self.row,terminal_summary={**self.row['terminal_summary'],k:v}),'m',self.plan)
        self.row['tool_events'][1]['observation']['source_sha256']='b'
        with self.assertRaises(ValueError):
            project(self.row,'m',self.plan)

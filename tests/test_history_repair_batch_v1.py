import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from environment.native_tools import history_repair_batch_v1 as m


class HistoryRepairBatch(unittest.TestCase):
    def setUp(self):
        self.mock_replay=patch.object(m,'replay',return_value=dict(accepted=True))
        self.mock_replay.start();self.addCleanup(self.mock_replay.stop)

    def fixture(self,root):
        episodes=[]
        for i in range(2):
            p=root/('plan-%d.json'%i);m.save(p,dict(schema='native-history-repair-study-v1',mode='model',trials=[dict(trial_id='trial-%d'%i)],producer_sources={n:m.sha(m.ROOT/n) for n in m.PRODUCER_FILES}))
            episodes.append(dict(episode_id='episode-%d'%i,plan=str(p),plan_sha256=m.sha(p)))
        d=dict(schema='history-repair-model-batch-v1',sources={n:m.sha(m.ROOT/n) for n in m.SOURCES},episodes=episodes,
            limits=dict(max_episode_starts=2,reported_tokens_stop_after_episode=100,wall_seconds_stop_after_episode=100,prune_completed_builds=False),
            research_question='Controller unit fixture, not real model evidence',stop_rule='No replacement')
        p=root/'design.json';m.save(p,d);return p,d

    def execute(self,plan,out,password):
        out.mkdir();p=m.read(plan);m.save(out/'started.json',dict(fixture=True))
        r=dict(trial_id=p['trials'][0]['trial_id'],plan_sha256=m.sha(plan),error=None,submitted=False,reported_tokens=10,
            terminal=dict(reward=None,category='agent_incomplete'),reserved_evaluation=None)
        m.save(out/'result.json',r);return r

    def test_completed_resume_never_invokes_model_again(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p,d=self.fixture(root);out=root/'batch'
            with patch.object(m,'execute',side_effect=self.execute) as execute:
                r=m.batch(p,out);self.assertEqual(execute.call_count,2);self.assertEqual(r['completed_records'],2)
            before={str(x.relative_to(out)):m.sha(x) for x in out.glob('episode-*/*') if x.is_file()}
            with patch.object(m,'execute',side_effect=AssertionError('Repeated model')):
                self.assertEqual(m.batch(p,out),r)
            self.assertTrue(all(m.sha(out/n)==h for n,h in before.items()))

    def test_launch_intent_and_incomplete_output_prevent_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p,d=self.fixture(root);out=root/'batch'
            with patch.object(m,'execute',side_effect=TimeoutError('observer interrupted')):
                with self.assertRaises(TimeoutError):m.batch(p,out)
            with patch.object(m,'execute') as execute:
                with self.assertRaisesRegex(RuntimeError,'no automatic retry'):m.batch(p,out)
                execute.assert_not_called()
            self.assertTrue((out/'episode-0-launch.json').exists());self.assertFalse((out/'episode-1-launch.json').exists())

    def test_stop_after_budget_keeps_remaining_unstarted(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p,d=self.fixture(root);d['limits']['reported_tokens_stop_after_episode']=5;m.save(p,d)
            with patch.object(m,'execute',side_effect=self.execute) as execute:
                r=m.batch(p,root/'batch');self.assertEqual(execute.call_count,1)
            self.assertEqual(r['planned'],2);self.assertEqual(r['stopped_reason'],'reported_token_stop');self.assertEqual(r['launched'],1)

    def test_same_exchange_identity_or_changed_dependencies_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p,d=self.fixture(root);m.validate(d)
            q=copy.deepcopy(d);q['episodes'][1].update(plan=q['episodes'][0]['plan'],plan_sha256=q['episodes'][0]['plan_sha256'])
            with self.assertRaises(ValueError):m.validate(q)
            q=copy.deepcopy(d);q['sources'].pop(next(iter(q['sources'])))
            with self.assertRaises(ValueError):m.validate(q)

    def test_cleanup_failure_preserves_seal_and_resume_never_repeats_model(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p,d=self.fixture(root);d['limits']['prune_completed_builds']=True
            for row in d['episodes']:
                plan=m.read(row['plan']);plan['config']='unit-only';m.save(row['plan'],plan);row['plan_sha256']=m.sha(row['plan'])
            m.save(p,d);out=root/'batch'
            with patch.object(m,'execute',side_effect=self.execute) as execute,patch.object(m,'prune',side_effect=RuntimeError('maintenance')):
                with self.assertRaisesRegex(RuntimeError,'maintenance'):m.batch(p,out)
                self.assertEqual(execute.call_count,1)
            self.assertTrue((out/'episode-0/completion.json').exists())
            self.assertEqual(m.read(out/'results.json')['completed_records'],1)
            with patch.object(m,'execute',side_effect=self.execute) as execute,patch.object(m,'prune',return_value=dict(removed=0)):
                self.assertEqual(m.batch(p,out)['completed_records'],2);self.assertEqual(execute.call_count,1)

    def test_audit_failure_stops_before_second_start(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p,d=self.fixture(root)
            with patch.object(m,'execute',side_effect=self.execute) as execute,patch.object(m,'replay',side_effect=ValueError('mismatch')):
                r=m.batch(p,root/'batch');self.assertEqual(execute.call_count,1)
            self.assertEqual(r['stopped_reason'],'audit_stop')
            self.assertEqual(r['completed_records'],1)
            self.assertFalse((root/'batch/episode-1-launch.json').exists())

    def test_mechanism_plan_cannot_start_model(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p,d=self.fixture(root)
            row=d['episodes'][0];plan=m.read(row['plan']);plan['mode']='mechanism';m.save(row['plan'],plan);row['plan_sha256']=m.sha(row['plan'])
            with self.assertRaises(ValueError):m.validate(d)

    def test_dispatch_preserves_prior_profiles(self):
        from scripts.generated_exchange_v6 import export
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'plan.json'
            for schema,module in [('native-history-repair-study-v1','scripts.history_repair_exchange_v1'),('native-engineering-material-study-v4','scripts.material_exchange_v4')]:
                m.save(p,dict(schema=schema))
                with patch(module+'.export',return_value={'sentinel':schema}) as selected:
                    self.assertEqual(export(p,'episode','out'),{'sentinel':schema});selected.assert_called_once()

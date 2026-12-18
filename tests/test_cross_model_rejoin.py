from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from research import cross_model_rejoin as rejoin, cross_model_resume as resume


class Resumption(TestCase):
    def test_one_service_never_skips_its_own_pending_trials(self):
        with TemporaryDirectory() as temp:
            entries = [{'trial': str(i), 'provider': ('qwen', 'deepseek')[i % 2]}
                       for i in range(6)]
            finished = {'0', '1', '3'}

            def inspect(folder, slot, policy):
                return 'sealed' if slot['trial'] in finished else 'pending'

            args = Path(temp), entries, 'frozen', {}
            with patch.object(resume.c, 'inspect_trial', side_effect=inspect):
                with self.assertRaises(ValueError):
                    resume.next_slot(*args)
                self.assertEqual(resume.next_slot(*args, 'deepseek'), entries[5])
                self.assertEqual(resume.next_slot(*args, 'rejoin'), entries[2])
                finished.add('4')
                for mode in ('rejoin', 'deepseek'):
                    with self.assertRaises(ValueError):
                        resume.next_slot(*args, mode)
                finished.add('2')
                self.assertEqual(resume.next_slot(*args, 'rejoin'), entries[5])
                finished.add('5')
                self.assertIsNone(resume.next_slot(*args, 'rejoin'))

    def test_failed_service_probes_are_reserved_not_reported_as_usage(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            body = dict(model=rejoin.MODELS['qwen'], max_tokens=4)
            ok = dict(model=body['model'], usage=dict(prompt_tokens=23, completion_tokens=2,
                                                     total_tokens=25))
            for i in range(1, 5):
                item = dict(test='availability only', request=body, started=2*i, ended=2*i+1)
                if i in (1, 4):
                    item.update(response=ok)
                else:
                    item.update(status=400, error=dict(code='Arrearage'))
                rejoin.save(root/f'availability-{i:02}.json', item)
            counts = rejoin.service(root, True)
            self.assertEqual(counts['requests'], 1)
            self.assertEqual(counts['pending_costs'], 2)
            self.assertEqual(counts['tokens'], 25+2*rejoin.rate.allowance(body)['tokens'])
            (root/'availability-02.json').rename(root/'missing')
            with self.assertRaises(ValueError):
                rejoin.service(root, True)

    def test_fresh_session_preserves_rejected_request_and_original_evidence(self):
        from research import cross_model_checker_report as report
        from research import cross_model_checker_retry as retry
        spec = report.read(report.OUT/'scope.json')
        missing = report.read(report.OUT/'continuation.json')['hold']
        self.assertFalse(missing['model_response'])
        self.assertIsNone(missing['reward'])
        schedule = report.released(spec, missing)
        self.assertEqual(len(set(s['index'] for s in schedule)), 6)
        self.assertNotIn(missing['trial'], [s['trial'] for s in schedule])
        self.assertEqual(schedule[-1]['trial'], retry.TRIAL)
        row = report.read(report.OUT/'training'/(retry.TRIAL+'.json'))
        self.assertEqual(row['requests'][0]['request'], missing['request'])
        self.assertEqual(report.exchange.analyze(row)['reward'], 1)
        with self.assertRaises(ValueError):
            report.released(spec, dict(missing, request='0'*64))

    def test_checker_control_must_execute_and_fail_for_the_right_reason(self):
        from research import cross_model_checker_report as report
        spec = report.read(report.OUT/'scope.json')
        self.assertEqual(report.gates(spec)['simulations'], 24)
        spec['industrial'][0]['checks'][0]['simulation_exit'] = 1
        with self.assertRaises(ValueError):
            report.gates(spec)

    def test_rejoined_providers_include_every_prior_branch(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            extra = home/'read-phase'
            extra.mkdir()
            rejoin.save(extra/'scope.json',dict(policy='p'))
            branches = ('validation','continuation','recovery')
            for index,name in enumerate(branches,1):
                branch = home/name
                branch.mkdir()
                rejoin.save(branch/'plan.json',dict(policy='p'))
                for key in rejoin.MODELS:
                    trial = branch/(key+'-1')
                    trial.mkdir()
                    usage = dict(prompt_tokens=index,completion_tokens=1,total_tokens=index+1)
                    rejoin.save(trial/'api-01.json',dict(response=dict(usage=usage)))
            freeze = resume.cost_anchor(extra)
            for mode in (None,'deepseek','rejoin'):
                used = resume.supplemental_usage(extra,dict(freeze,active_provider=mode),'p')
                for key in rejoin.MODELS:
                    counts = used[key]
                    expected = 0 if mode=='deepseek' and key=='qwen' else 3
                    self.assertEqual(counts['starts'],expected)
                    self.assertEqual(counts['tokens'],3*expected)
                    self.assertEqual(counts['prompt'],2*expected)
                    self.assertEqual(counts['output'],expected)
            del freeze['supplemental_files']['recovery']
            with self.assertRaisesRegex(ValueError,'Incomplete supplemental'):
                resume.supplemental_usage(extra,dict(freeze,active_provider='rejoin'),'p')

    def test_remainder_binds_exact_order_and_only_start_caps(self):
        matrix = [dict(trial=str(i),provider=('deepseek','qwen')[i%2]) for i in range(6)]
        extra = dict(deepseek=dict(starts=1),qwen=dict(starts=2))
        approval = dict(schema='paired-remainder-v1',policy='p',completed=4,
                        prefix=resume.digest(['0','1','2','3']),remaining=['4','5'],
                        max_starts=dict(deepseek=4,qwen=5))
        self.assertEqual(resume.suffix_caps(approval,'p',matrix,extra),approval['max_starts'])
        for change in [dict(prefix='other'),dict(policy='other'),dict(remaining=['5','4']),
                       dict(remaining=['1','4','5']),dict(max_micro_cny=10),
                       dict(max_starts=dict(deepseek=5,qwen=5)),dict(completed=True)]:
            with self.assertRaises(ValueError):
                resume.suffix_caps(dict(approval,**change),'p',matrix,extra)

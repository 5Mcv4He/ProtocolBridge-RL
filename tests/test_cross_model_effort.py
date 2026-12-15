import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research import cross_model_effort as effort


class EffortTests(unittest.TestCase):
    def test_historical_denominators(self):
        result=effort.collect()
        self.assertEqual(result,effort.read(effort.report.HOME/'pilot-effort.json'))
        x=result['summary']['deepseek']
        self.assertEqual((x['with_response'],x['binary'],x['success'],x['null_rewards']),(3,2,1,1))
        self.assertIsNone(result['summary']['qwen']['success_per_responding'])
        rows={t['trial']:t for t in result['trials']}
        first=rows['cm1-compat']
        self.assertEqual([first[k] for k in ('edits','after_test_budget','unchanged','revisited')],[12,8,1,1])
        self.assertIsNone(first['tool_receipts']['simulation']['recorded_seconds'])
        self.assertFalse(rows['cm1-order']['binary_public_for_submission'])
        self.assertIsNone(first['binary_public_for_submission'])
        self.assertTrue(rows['cm1-swd']['binary_public_for_submission'])

    def test_interruption_does_not_create_reward(self):
        slot=dict(trial='x',provider='qwen')
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'x'
            p.mkdir()
            def inspect():
                counters,_=effort.attempt(p,slot,'digest',False)
                return effort.aggregate([dict(provider='qwen',**counters)])['qwen']
            self.assertEqual(inspect()['without_response'],1)
            event=dict(request=dict(model='qwen4-max'),started=20)
            f=p/'api-01.json'
            f.write_text(json.dumps(event))
            with self.assertRaises(ValueError):
                inspect()
            (p/'slot.json').write_text(json.dumps(dict(slot=slot,policy='digest')))
            self.assertEqual(inspect()['missing_request_receipts'],1)
            with self.assertRaises(ValueError):
                effort.attempt(p,slot,'digest',True)
            event.update(response=dict(choices=[]))
            f.write_text(json.dumps(event))
            self.assertEqual(inspect()['unmetered_responses'],1)
            self.assertIsNone(inspect()['reported_tokens'])
            usage=dict(prompt_tokens=20,completion_tokens=1,total_tokens=21)
            event.update(response=dict(usage=usage))
            f.write_text(json.dumps(event))
            s=inspect()
            self.assertEqual((s['unsealed'],s['with_response'],s['null_rewards'],s['reported_tokens']),(1,1,0,21))
            self.assertIsNone(s['success_per_binary'])

    def test_cache_counts_once(self):
        u=dict(prompt_tokens=20,completion_tokens=1,total_tokens=21)
        events=[dict(response=dict(usage=u))]
        self.assertIsNone(effort.usage(events)['cached_input'])
        u.update(prompt_cache_hit_tokens=17,prompt_tokens_details=dict(cached_tokens=17))
        self.assertEqual(effort.usage(events)['cached_input'],17)
        u['prompt_cache_hit_tokens']=16
        with self.assertRaises(ValueError):
            effort.usage(events)

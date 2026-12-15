import json
import os
import tempfile
import unittest
from pathlib import Path
from collections import Counter
from unittest.mock import patch

from research.cross_model_v1 import campaign, episode, exchange, repair, report, transport
from research.cross_model_v1.registry import schedule

HOME = report.HOME


class TestCampaign(unittest.TestCase):
    def test_pilot(self):
        self.assertEqual(report.verify(),episode.read(HOME/'inventory.json'))
        self.assertEqual([r['reward'] for r in episode.read(HOME/'results.json')],[None,1,0])

    def test_request_parity(self):
        a,b = [transport.payload(k,[],'tests.json') for k in transport.MODELS]
        self.assertEqual(a.pop('thinking'),{'type':'disabled'})
        self.assertFalse(b.pop('enable_thinking'))
        self.assertNotEqual(a.pop('model'),b.pop('model'))
        self.assertEqual(a,b)
        self.assertEqual([t['function']['name'] for t in a['tools']],['read','edit','test','submit'])

    def test_subscription_closed(self):
        with patch.dict(os.environ,{'DASHSCOPE_API_KEY':'sk-sp-'+'invalid'}):
            with self.assertRaises(ValueError):
                transport.endpoint('qwen')

    def test_replay_rejects_changed_feedback(self):
        for field in ('submission','request','calls','public','trace','tokens'):
            row=episode.read(HOME/'training/swd.json')
            if field=='submission':
                row['submission']+=' '
            if field=='request':
                row['requests'][-1]['request']='different'
            if field=='calls':
                row['requests'][1]['response']['choices'][0]['message']['tool_calls'][0]['function']['arguments']='{}'
            if field=='public':
                row['public']['public-04']['reward']=0
            if field=='trace':
                row['trace'][3]['observation_delivered']=False
            if field=='tokens':
                row['requests'][0]['response']['usage']['total_tokens']+=1
            with self.subTest(field=field), self.assertRaises((ValueError,RuntimeError)):
                exchange.replay(row)

    def test_transport_truncation(self):
        row=episode.read(HOME/'training/swd.json')
        r=row['requests'][0]['response']
        r['choices'][0]['finish_reason']='length'
        with self.assertRaises(ValueError):
            transport.calls(r)

    def test_order_repair(self):
        original=episode.read(repair.PARENT/'workspace/tests.json')
        self.assertIsNone(repair.violation(original,[original[10],original[9]]))
        self.assertEqual(repair.violation(original,[original[1],original[0]]),2)
        self.assertEqual(repair.violation(original,[original[0]]*2),2)
        with self.assertRaises(ValueError):
            repair.derive(json.dumps(original).encode())

    def test_matrix(self):
        entries,matrix=campaign.inventory(HOME/'registry')
        self.assertEqual(len(entries),154)
        self.assertEqual(len(matrix),888)
        self.assertEqual(Counter(x['repeat'] for x in matrix),{1:296,2:296,3:296})
        self.assertEqual(len({x['condition'] for x in matrix}),148)
        self.assertEqual(len({r['base'] for r in entries.values()}),93)
        self.assertEqual(len([r for r in entries.values() if r.get('alias')]),6)
        self.assertEqual([x['repeat'] for x in matrix],sorted(x['repeat'] for x in matrix))

    def test_crash_fences(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/'deepseek-abc'
            self.assertEqual(campaign.inspect_trial(p,{},'p'),'pending')
            p.mkdir()
            episode.save(p/'api-01.json',dict(started=1))
            self.assertEqual(campaign.inspect_trial(p,{},'p'),'review_required')
            with self.assertRaises(ValueError):
                campaign.meter(root,'deepseek')
            episode.save(p/'result.json',dict(reward=0))
            episode.save(p/'slot.json',dict(slot={},policy='p'))
            episode.save(p/'completion.json',dict(evidence_files=campaign.evidence_files(p),
                                                   result_sha256=episode.sha(p/'result.json')))
            self.assertEqual(campaign.inspect_trial(p,{},'p'),'sealed')
            episode.save(p/'result.json',dict(reward=1))
            with self.assertRaises(ValueError):
                campaign.inspect_trial(p,{},'p')

    def test_cost_stop(self):
        policy=dict(deadline_utc_seconds=10**10,reported_tokens_stop=20000,max_micro_cny=100000,
                    input_micro_cny=2,output_micro_cny=8)
        body=dict(max_tokens=7000)
        campaign.reserve(policy,Counter(),body)
        for used in (Counter(tokens=19000),Counter(output=9999)):
            with self.assertRaises(ValueError):
                campaign.reserve(policy,used,body)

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

    def test_shared_endpoint_requires_explicit_mainland_region(self):
        with patch.dict(os.environ,{'DASHSCOPE_API_KEY':'sk-'+'fixture'},clear=True):
            for region in ('','other'):
                os.environ['DASHSCOPE_REGION']=region
                with self.assertRaises(ValueError):
                    transport.endpoint('qwen')
            os.environ['DASHSCOPE_REGION']='cn-beijing'
            self.assertEqual(transport.endpoint('qwen')[0],
                'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions')
            os.environ['DASHSCOPE_WORKSPACE_ID']=''
            with self.assertRaises(ValueError):
                transport.endpoint('qwen')
            os.environ['DASHSCOPE_WORKSPACE_ID']='my-workspace'
            self.assertEqual(transport.endpoint('qwen')[0],
                'https://my-workspace.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/chat/completions')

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

    def test_pairing_missing_kept(self):
        from research.cross_model_v1.pairs import pair_summary
        rows,matrix=campaign.inventory(HOME/'registry')
        none=pair_summary(rows,matrix,{})
        self.assertIsNone(none['mean_base_difference'])
        self.assertEqual(none['pairs'],{'pending/pending':444})
        seen={}
        for s in matrix[:4]:
            seen[s['trial']]=dict(s,reviewed=True,reward=int(s['provider']=='qwen'))
        seen[matrix[2]['trial']]['reward']=None
        x=pair_summary(rows,matrix,seen)
        self.assertEqual(x['paired_binary_slots'],1)
        self.assertEqual(x['mean_base_difference'],-1)
        self.assertIsNone(x['leave_one_base_out'])
        seen[matrix[1]['trial']]['task']='foreign'
        with self.assertRaises(ValueError):
            pair_summary(rows,matrix,seen)

    def test_unexecuted_calls_after_submit(self):
        row=episode.read(HOME/'training/swd.json')
        calls=row['requests'][-1]['response']['choices'][0]['message']['tool_calls']
        calls.append(dict(id='late',type='function',function=dict(name='edit',arguments='{}')))
        exchange.replay(row)
        self.assertEqual(row['trace'][-1]['action']['tool'],'submit')

    def test_duplicate_in_batch_never_executes(self):
        row=episode.read(HOME/'training/swd.json')
        calls=row['requests'][0]['response']['choices'][0]['message']['tool_calls']
        calls[1]['id']=calls[0]['id']
        with self.assertRaises(ValueError):
            exchange.replay(row)

    def test_frontier_waits_for_both(self):
        _,slots=campaign.inventory(HOME/'registry')
        states={s['trial']:'sealed' for s in slots}
        self.assertIsNone(campaign.frontier(slots,states))
        for s in slots:
            if s['provider']=='qwen' and s['repeat']<=2:
                states[s['trial']]='pending'
        self.assertEqual(campaign.frontier(slots,states),1)
        for s in slots:
            if s['repeat']==1:
                states[s['trial']]='sealed'
        self.assertEqual(campaign.frontier(slots,states),2)

    def test_no_hidden_feedback(self):
        from research.cross_model_v1 import feedback
        from task_families.fifo_subset_v1 import scope_v2
        trace=episode.read(HOME/'training/compat.json')['trace']
        raw=trace[2]['action']['content'].encode()
        r=episode.read(HOME/'training/compat.json')['public']['public-04']
        r.update(schema='fifo-subsequence-scope-v2',goal='detect',grader_sha256=episode.sha(scope_v2.__file__))
        self.assertEqual(feedback.hint(raw,r)['first_unmatched_row'],9)
        for key,bad in [('evaluation_role','heldout'),('evaluation_role','terminal'),
                        ('source_sha256','other'),('grader_sha256','unknown')]:
            with self.assertRaises(ValueError):
                feedback.hint(raw,dict(r,**{key:bad}))

    def test_checkpoint_goals(self):
        from research.cross_model_v1 import checkpoints as cp
        for name,expected in zip(cp.STARTS,(2,1)):
            desc,witness=cp.proof(name)
            self.assertEqual(desc['width'],expected)
            rows=json.loads(cp.origin(name))
            seq=cp.decode(cp.data(witness),rows,expected)
            bad=next(x for k,x,_ in cp.controls(name) if k=='intermediate_loss')
            self.assertEqual(seq[-1],cp.decode(cp.data(bad),rows,expected)[-1])
            self.assertEqual(len(seq[-1]),6)
            for broken in ([],[[]],[[1,1]],[[1],[1]],[[False]],[[1.0]],[[0]],[[17]],[[1,2,3]]):
                with self.assertRaises(ValueError):
                    cp.decode(cp.data(broken),rows,expected)
        with self.assertRaises(ValueError):
            cp.route([0]*5,{31,1})

    def test_pilot_resume_uses_no_live_api(self):
        # Replay the public SWD calls in memory as a synthetic transport fixture.
        # No production controller, hardware or service is replaced outside the test.
        from contextlib import ExitStack
        from unittest.mock import Mock
        import copy
        target=campaign.PILOT
        rows,_=campaign.inventory(HOME/'registry')
        row=next(r for r in rows.values() if r['task_id']==target)
        original=episode.read(HOME/'training/swd.json')
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            folder=Path(tmp)
            root=folder/'queue'
            bundle=folder/'bundle.json'
            episode.save(bundle,{'activities':{target:{'source_files':{}}}})
            policy=folder/'policy.json'
            budget=dict(input_micro_cny=10,output_micro_cny=30,deadline_utc_seconds=10**10,
                        max_starts=1,max_micro_cny=10**7,reported_tokens_stop=10**6)
            episode.save(policy,dict(index=episode.sha(HOME/'registry/index.json'),bindings=episode.sha(bundle),
                providers={'qwen':budget},source_files={},root=str(root),mode='compatibility',enabled=[target]))
            task=original['task']
            files={k:folder/k for k in original['initial']}
            for k,p in files.items():
                p.write_bytes(original['initial'][k].encode())
            def oracle(src,dest,role):
                dest.mkdir()
                r=dict(original['terminal'],evaluation_role=role)
                self.assertEqual(r['source_sha256'],episode.sha(src))
                episode.save(dest/'result.json',r)
                return r
            def replay(g,d,role,h):
                r=episode.read(d/'result.json')
                self.assertEqual((r['evaluation_role'],r['source_sha256']),(role,h))
                return r
            fake=Mock(grade=Mock(side_effect=oracle))
            stack.enter_context(patch("builtins.print"))
            stack.enter_context(patch.object(campaign.adapters,'select',return_value=(task,files,fake,replay)))
            stack.enter_context(patch.object(campaign.pool,'catalog',return_value=[row]))
            stack.enter_context(patch.object(campaign,'code',return_value={}))
            stack.enter_context(patch.object(campaign,'endpoint'))
            responses=[dict(copy.deepcopy(e['response']),model='qwen4-max') for e in original['requests']]
            http=stack.enter_context(patch.object(transport,'post',side_effect=responses))
            def run():
                return campaign.execute(policy,root,HOME/'registry',bundle,'qwen',lambda r:None,1)
            self.assertEqual(run()['starts'],1)
            self.assertEqual(run()['starts'],1)
            self.assertEqual(http.call_count,len(responses))
            self.assertEqual(fake.grade.call_count,3)
            d=root/'qwen-compatibility-swd'
            self.assertEqual(campaign.compatibility('qwen',d,rows,{}),episode.sha(d/'completion.json'))
            with self.assertRaises(ValueError):
                campaign.compatibility('deepseek',d,rows,{})
            (d/'reserved.json').write_text('{}')
            with self.assertRaises(ValueError):
                run()

    def test_bound_inventory_coverage(self):
        rows,matrix=campaign.inventory(HOME/'registry')
        review=episode.read(HOME/'binding-review.json')
        self.assertEqual(set(review['conditions']),{s['condition'] for s in matrix})
        self.assertEqual(review['index'],episode.sha(HOME/'registry/index.json'))
        self.assertEqual(review['by_kind'],{'finite':24,'generated':53,'activity':71})
        self.assertEqual(len(review['historical']),11)
        for key,v in review['historical'].items():
            self.assertEqual(v['full_design'],'hold')
            self.assertEqual(episode.sha(v['replay']),v['sha'])
            self.assertIn((key,v['repair']),{(r['base'],r['task_id']) for r in rows.values()})

    def test_historical_lineage(self):
        crosswalk=episode.read(HOME/'history-map.json')
        src=HOME/'registry/history.jsonl'
        self.assertEqual(crosswalk['origin'],episode.sha(src))
        rows=campaign.lines(src)
        self.assertEqual(sorted(i for study in crosswalk['studies'].values() for i in study['rows']),
                         list(range(1,len(rows)+1)))
        cluster={k:g for g,v in crosswalk['keep_together'].items() for k in v}
        members={}
        for r in rows:
            if r['initial']:
                self.assertEqual(members.setdefault(r['initial'],cluster[r['task']]),cluster[r['task']])
        self.assertTrue(all(cluster[r['task_id']]==cluster[r['base']] for r in
                            campaign.lines(HOME/'registry/entries.jsonl')))

    def test_role_exercises(self):
        cases=episode.read(HOME/'role-controls.json')
        self.assertEqual(cases['plan']['model_calls'],0)
        self.assertEqual(len(cases['results']),4)
        for checks in cases['results'].values():
            self.assertEqual([g['reward'] for g in checks],[0,1,1,1])
            self.assertEqual([g['role'] for g in checks],['public','public','terminal','heldout'])
            self.assertEqual(len({g['source_sha256'] for g in checks[1:]}),1)
            self.assertNotEqual(checks[0]['source_sha256'],checks[-1]['source_sha256'])
            self.assertEqual(len({g['receipt'] for g in checks}),4)
        self.assertEqual(cases['results']['serial_pulse_repair_v1'][0]['category'],'missing_activity')

    def test_control_attribution(self):
        expected={'finite':(4,8),'route':(2,2),'material':(3,3)}
        for kind,(good,bad) in expected.items():
            cases=episode.read(HOME/(kind+'-controls.json'))['controls']
            self.assertEqual(Counter(x['reward'] for x in cases),{1:good,0:bad})
            for key in {x['task'] for x in cases}:
                self.assertEqual({x['reward'] for x in cases if x['task']==key},{0,1})
            self.assertTrue(all(x['category'] in {'pass','transaction_mismatch','transaction_functional_error',
                'protocol_timing_error','transition_mismatch','not_equivalent'} for x in cases))

    def test_checkpoint_receipts(self):
        from research.cross_model_v1 import checkpoints as cp
        result=episode.read(HOME/'checkpoint-controls.json')
        self.assertEqual(result['design'],cp.design())
        evidence=[]
        for name,controls in result['terminal'].items():
            design=result['design']['cases'][name]
            self.assertEqual(design['condition']['outcomes'],
                             result['prior_mask_review']['projection'][name]['outcomes'])
            self.assertEqual(controls.keys(),design['challenges'].keys())
            for key,r in controls.items():
                case=design['challenges'][key]
                self.assertEqual(r['source_sha256'],case['source'])
                self.assertEqual(r['reward'],case['expect'])
                self.assertEqual(len(r.get('checks',[])),case['builds'])
                evidence.extend(c['archive'] for c in r.get('checks',[]))
            miss=controls['intermediate_loss']['checks']
            self.assertEqual(miss[-1]['detected'],4)
            self.assertTrue(any(s['detected']<4 for s in miss[:-1]))
        for r in result['transport']['roles'].values():
            evidence.extend(r['archives'])
        self.assertEqual(len(evidence),34)
        self.assertEqual(len(set(evidence)),34)
        long_case=episode.read(HOME/'checkpoint-long.json')
        self.assertEqual(long_case['original'],episode.sha(HOME/'checkpoint-controls.json'))
        self.assertEqual(long_case['model_requests'],0)
        flow=long_case['transport']
        self.assertEqual(flow['task'],'fifo_checkpoint_submitted_v1')
        self.assertEqual(flow['public'],['INVALID','FAIL','PASS'])
        self.assertEqual(flow['terminal'],1)
        self.assertEqual({k:v['events'] for k,v in flow['roles'].items()},
                         {'session/public-06':540,'session/public-08':540,'session/terminal':540,'reserved':630})
        for r in flow['roles'].values():
            self.assertEqual(len(r['archives']),9)
            evidence.extend(r['archives'])
        self.assertEqual(len(set(evidence)),70)

    def test_direct_candidate_uses(self):
        from research.cross_model_uses import pilot, summary
        reviewed=pilot()
        self.assertEqual(reviewed,episode.read(HOME/'pilot-uses.json'))
        self.assertEqual(reviewed['reviewed'],3)
        self.assertEqual(len({i['keep_together'] for i in reviewed['rows']}),2)
        self.assertEqual(reviewed['totals']['correct_delivery_candidate'],1)
        inv=episode.read(HOME/'inventory.json')
        files=[(HOME/'training'/k,v) for k,v in inv['direct_projection'].items()]
        index=episode.read(HOME/'history-map.json')
        withheld=summary(files,HOME/'registry',index,{'swd_read_v1'})
        self.assertNotIn('correct_delivery_candidate',withheld['totals'])
        self.assertEqual(withheld['totals']['quality_review_only'],1)
        with self.assertRaises(ValueError):
            summary(files+files,HOME/'registry',index,set())

    def test_adaptive_questions_need_three_binary_pairs(self):
        from research.cross_model_uses import nominations
        _,matrix=campaign.inventory(HOME/'registry')
        key=matrix[0]['condition']
        slots=[s for s in matrix if s['condition']==key]
        records={s['trial']:dict(reviewed=True,reward=1,verified_repair=False)for s in slots}
        self.assertEqual(nominations(matrix,records,set()),{})
        records[slots[0]['trial']]['reward']=0
        reasons=nominations(matrix,records,set())[key]['reasons']
        self.assertEqual(reasons,{'discordant_pair':1,'within_model_variation':1})
        self.assertEqual(nominations(matrix,records,{slots[0]['task']}),{})
        records[slots[-1]['trial']]['reward']=None
        self.assertEqual(nominations(matrix,records,set()),{})

    def test_coverage_is_not_historical_credit(self):
        from research import cross_model_coverage as coverage
        rows=coverage.table()
        self.assertEqual(len(rows),154)
        self.assertEqual(sum(r['same_spec_and_start'] for r in rows),218)
        self.assertEqual(sum(r['deepseek_pilot_exact_id'] for r in rows),2)
        self.assertEqual(sum(r['scope']=='bound' and not r['same_spec_and_start'] for r in rows),53)
        for name in transport.MODELS:
            self.assertEqual(sum(r[name+'_pending'] for r in rows),444)
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'report.csv'
            coverage.write(path,rows)
            self.assertEqual(path.read_bytes(),(HOME/'coverage.csv').read_bytes())

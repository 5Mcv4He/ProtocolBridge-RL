"""V17 historical repair exchange: native proposals, executed actions and received feedback stay distinct.

Only whitelisted terminal/evaluation summaries are copied. Runtime streams,
private inputs, operational configuration and EDA logs remain in local storage.
"""
import argparse,copy,hashlib,json
from pathlib import Path
from environment.native_tools.audit import audit
from scripts.check_history_repair_replay_v1 import check as replay
from scripts.material_grade_audit import grade_cost as domain_grade_cost
from environment.material_domains_v1 import load
from environment.task_pool_v4 import active_holds,REVIEWS
from environment.history_repair_view_v1 import resolve

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,value):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def export(planfile,episode,out):
    planfile=Path(planfile);plan=json.loads(planfile.read_text());episode=Path(episode);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    if plan.get('schema')!='native-history-repair-study-v1' or plan.get('mode')!='model' or len(plan['trials'])!=1:raise ValueError('One frozen model episode required')
    profile=load(plan['domain'])
    def grade_cost(path):return domain_grade_cost(path,plan['domain'])
    def artifact(data,suffix='.txt'):
        raw=data if isinstance(data,bytes) else data.encode();h=hashlib.sha256(raw).hexdigest();name='artifacts/'+h+suffix
        p=out/name;p.parent.mkdir(exist_ok=True);p.write_bytes(raw);return {'file':name,'sha256':h}
    training=[];evaluation=[];research=[]
    def grade_summary(value):
        if value is None:return None
        keys=('reward','category','verification_complete','source_sha256','input_sha256','grader_sha256','compile_exit','simulation_exit','compile_wall_seconds','simulation_wall_seconds','wall_seconds','frozen_input_sha256','package_manifest_sha256','evaluation_role','adapter_wall_seconds')
        return {k:value[k] for k in keys if k in value}
    for row in plan['trials']:
        path=episode
        if not (path/'started.json').exists():continue
        try:
            replay(path)
        except Exception as e:
            research.append({'trial_id':row['trial_id'],'task_id':row['repair']['repair_id'],'base_task_id':row['task_id'],'status':'started_not_audited',
                             'reason_type':type(e).__name__,'started_record_sha256':sha(path/'started.json'),
                             'result_sha256':sha(path/'result.json') if (path/'result.json').exists() else None,
                             'training_exported':False})
            continue
        result=json.loads((path/'result.json').read_text());session=path/'session'
        if result['plan_sha256']!=sha(planfile):raise ValueError('Plan mismatch')
        calls=json.loads((session/'native-calls.json').read_text());requests=json.loads((session/'native-requests.json').read_text());events=json.loads((path/'events.json').read_text())
        checked=audit(events,calls,requests,result['submitted'])
        if checked!=json.loads((path/'audit.json').read_text()):raise ValueError('Audit mismatch')
        metadata=json.loads((session/'session.json').read_text());filename=metadata['deliverable']
        admission=profile.validate(row['admission'],plan['config'])
        package=Path(admission['package'])
        task,repair=resolve(row['repair'],plan['domain'],row['admission'],plan['config'],row['task_id'])
        initial=task/'workspace'/filename
        if sha(initial)!=metadata['initial_sha256'] or result['task_id']!=repair['repair_id']:raise ValueError('Initial repair materials differ')
        research.append({'trial_id':row['trial_id'],'task_id':row['repair']['repair_id'],'base_task_id':row['task_id'],'status':'audited',
                         'result_sha256':sha(path/'result.json'),'training_exported':True})
        traces=copy.deepcopy(json.loads((session/'trace.json').read_text()))
        for event in traces:
            action=event['action'];obs=event['observation']
            if 'content' in action:action['content_artifact']=artifact(action.pop('content'))
            if 'content' in obs:obs['content_artifact']=artifact(obs.pop('content'))
        native=[]
        for c in calls:
            native.append({'call_id':c['request']['call_id'],'tool':c['request']['name'],'arguments_artifact':artifact(c['raw_arguments'],'.json'),
                'action_index':c['action_index'],'executed':c['executed'],'transport_returned':c['transport_returned'],
                'feedback_text_sha256':c['observation_text_sha256'],'model_receipt_confirmed':c['model_receipt_confirmed'],
                'argument_projection':c.get('argument_projection')})
        messages=[];schemas=[];model_ms=0;step_start={}
        for r in events:
            e=r.get('notification',{}).get('payload',{}).get('event',{});d=e.get('data',{})
            if e.get('type')=='step/start':step_start[(d['turn'],d['step'])]=e['time']
            elif e.get('type')=='request/header':schemas.append(d['header'].get('tools',[]))
            elif e.get('type')=='assistant/message':
                model_ms+=e['time']-step_start.get((d['turn'],d['step']),e['time'])
                blocks=[]
                for b in d['message']['content']:
                    if b['type']=='tool-call':blocks.append({'type':'tool-call','id':b['id'],'name':b['name'],'arguments_artifact':artifact(b['arguments'],'.json')})
                    elif b['type']=='text':blocks.append({'type':'text','text':b['text']})
                messages.append({'event_seq':e['seq'],'turn':d['turn'],'step':d['step'],'content':blocks,'usage':d.get('usage')})
        submitted=artifact((session/'submission'/filename).read_bytes(),Path(filename).suffix) if result['submitted'] else None
        terminal=result['terminal']
        if submitted and terminal.get('source_sha256') not in (None,submitted['sha256']):raise ValueError('Final result differs from exported artifact')
        public=[json.loads(p.read_text()) for p in sorted(session.glob('public-*/result.json'))]
        grade_dirs=sorted(session.glob('public-*'))
        if (session/'terminal/result.json').exists():grade_dirs.append(session/'terminal')
        training_costs=[dict(grade_cost(p),role='terminal' if p.name=='terminal' else 'public') for p in grade_dirs if (p/'result.json').exists()]
        episode=sha(planfile)+':'+row['trial_id']
        training.append({'schema':'pb-tool-trajectory-v17','episode_id':episode,'task_id':row['repair']['repair_id'],'base_task_id':row['task_id'],
          'quality_review':{'active_holds':[h['id'] for h in active_holds(plan['domain'])], 'registry_sha256':sha(REVIEWS), 'training_selection_allowed':False if active_holds(plan['domain']) else None, 'raw_reward_preserved':True},
          'cohort':{'study':plan.get('study_id',sha(planfile)), 'domain':plan['domain'],'model':plan['model'],'protocol':result['schema'],'reasoning':plan.get('reasoning_effort'),'max_actions':plan['max_actions'],'max_tests':plan['max_tests'],'max_requests':plan['max_requests']},
          'versions':{'source_commit':plan.get('source_commit'),'source_manifest':plan['source_files'],'plan_sha256':sha(planfile),'harness':plan.get('harness'), 'consumer_sources':plan['producer_sources'],'task_package_sha256':admission['package_manifest_sha256'],'admission_sha256':row['admission_sha256']},
          'initial_prompt':plan['prompts'][filename],'native_tool_schemas':schemas,
          'repair_origin':{'origin':repair['origin'],'initial_sha256':repair['initial_sha256'],'starter_manifest_sha256':row['repair']['manifest_sha256'],'public_witness':repair['witness'],'new_functional_contract':False},
          'task_inputs':{'spec':artifact((task/'spec.md').read_bytes()),'initial_artifact':artifact(initial.read_bytes(),initial.suffix)},
          'model_messages':messages,'native_calls':native,'model_requests':requests,'tool_events':traces,'final_submission':submitted,
          'outcome':{'reward':terminal.get('reward'),'category':terminal.get('category'),'submitted':result['submitted'],'valid_submission':False if not result['submitted'] or terminal.get('category')=='invalid_submission' else (True if terminal.get('reward') is not None else None),'infrastructure':bool(result['error'] or terminal.get('category') in ('infrastructure_error','infrastructure_timeout'))},
          'resources':{'reported_tokens':result['reported_tokens'],'tokens':result['reported_tokens'],'actions':result['actions'],'edits':result['edits'],'public_test_calls':result['public_test_calls'],'wall_seconds':result['wall_seconds'],'model_step_wall_seconds':round(model_ms/1000,4),'compile_calls_training':sum(g['compile_attempts'] for g in training_costs),'grade_costs_training':training_costs,'api_cost':None},
          'terminal_summary':grade_summary(terminal),'audit':checked,'optimizer_inputs_available':{'token_ids':False,'behavior_log_probabilities':False,'exact_model_weights':False,'raw_tool_argument_text':True,'assistant_text':True}})
        evaluation.append({'episode_id':episode,'reserved_evaluation':grade_summary(result.get('reserved_evaluation')),'cost':grade_cost(path/'reserved-evaluation') if (path/'reserved-evaluation/result.json').exists() else None})
    for name,rows in [('training/rollouts.jsonl',training),('evaluation/heldout.jsonl',evaluation),('research/started.jsonl',research)]:
        p=out/name;p.parent.mkdir(exist_ok=True);p.write_text(''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in rows))
    write(out/'analysis/offline.json',{'intermediate_candidates_regraded':False,'note':'No posthoc candidate grades are included or used to select records.'})
    files={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()}
    write(out/'manifest.json',{'schema':'pb-exchange-manifest-v17','records':len(training),'started_records':len(research),'not_audited':sum(r['status']=='started_not_audited' for r in research),'exporter_sha256':sha(__file__),'auditor_sha256':sha(Path(__file__).with_name('check_history_repair_replay_v1.py')),'grade_auditor_sha256':sha(Path(__file__).with_name('material_grade_audit.py')),'files':files,'domain':plan['domain'],'quality_reviews_sha256':sha(REVIEWS),'offline_dependencies':{n:sha(Path(__file__).resolve().parents[1]/n) for n in ('scripts/check_history_repair_replay_v1.py','scripts/material_grade_audit.py','scripts/register_grade_audit.py','environment/task_pool_v4.py')},'scope':'Actual native proposals and feedback, including failed/incomplete episodes. Exchange is not proof of training utility; evaluation is separate.'})
    return {'records':len(training),'started_records':len(research),'manifest_sha256':sha(out/'manifest.json')}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('plan');p.add_argument('episode');p.add_argument('out');a=p.parse_args();print(json.dumps(export(a.plan,a.episode,a.out)))

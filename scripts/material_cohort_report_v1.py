"""Curate audited material episodes without model/EDA calls or heldout selection.

Consumes a completed/stopped bounded cohort. Original grades are never changed.
Actual source-bound public observations determine behavior labels; evaluation
is reported separately. Missing/unauditable starts stay in the denominator.
"""
import argparse,json
from pathlib import Path
from scripts.generated_exchange_v4 import export
from scripts.material_behavior_v3 import analyze
from environment.frozen_eda_job_v1 import sha,save
from environment.native_tools.material_batch_v2 import validate
from environment.native_tools.package_batch import evidence_files


def read(p):return json.loads(Path(p).read_text())


def use_labels(behavior):
    tests=behavior['public_tests'];edits=behavior['edits'];labels=[]
    if tests and tests[0]['verdict']=='PASS':
        labels.append('first_edited_candidate_public_pass' if edits and tests[0]['source_sha256']==edits[0]['source_sha256'] else 'first_tested_candidate_public_pass')
    if any(a['verdict']=='FAIL' and a['model_receipt_confirmed'] and b['verdict']=='PASS' and a['source_sha256']!=b['source_sha256']
           for i,a in enumerate(tests) for b in tests[i+1:]):labels.append('observed_public_fail_to_pass')
    if behavior['observed_public_pass_to_fail']:labels.append('observed_public_regression')
    if behavior['final_known_public_failure']:labels.append('known_failed_final_candidate')
    if behavior['final_public_verdict']=='UNTESTED':labels.append('final_candidate_not_publicly_tested')
    if behavior['final_public_verdict']=='INVALID':labels.append('final_candidate_rejected_by_source_policy')
    if not edits:labels.append('no_executed_edit')
    if behavior['final_public_verdict']=='UNSUBMITTED':labels.append('no_submitted_source')
    return labels


def report(designfile,runs,out,operator_stop=None):
    designfile,runs,out=Path(designfile),Path(runs),Path(out);design=validate(read(designfile))
    actual=read(runs/'results.json')
    if read(runs/'design.json')!=design:raise ValueError('Changed execution design')
    if operator_stop is not None:
        stop=read(operator_stop)
        launched=[r['episode_id'] for r in design['episodes'] if (runs/(r['episode_id']+'-launch.json')).exists()]
        if (stop.get('schema')!='material-batch-operator-stop-v1' or stop.get('design_sha256')!=sha(designfile)
            or stop.get('reason')!='quality_review_source_policy' or stop.get('completed_episodes')!=launched
            or stop.get('all_started_sealed') is not True or stop.get('all_solver_stops_confirmed') is not True
            or stop.get('model_replacements')!=0):raise ValueError('Unconfirmed boundary stop')
        for name in launched:
            if read(runs/name/'result.json').get('solver_stop_confirmed') is not True:raise ValueError('Runtime still active')
        actual=dict(actual,stopped_reason=stop['reason'])
    if actual['stopped_reason'] is None:raise ValueError('Stopped or completed frozen batch required')
    out.mkdir(parents=True,exist_ok=False);rows=[];exports=[];uses=[]
    for i,e in enumerate(design['episodes']):
        d=runs/e['episode_id'];launch=runs/(e['episode_id']+'-launch.json')
        if not launch.exists():continue
        if not (d/'completion.json').exists():raise ValueError('Incomplete episode requires separate interrupted-record review')
        result=read(d/'result.json');seal=read(d/'completion.json')
        if seal!={'result_sha256':sha(d/'result.json'),'plan_sha256':e['plan_sha256'],'evidence_files':evidence_files(d)}:raise ValueError('Episode seal changed')
        p=read(e['plan']);row=dict(trial_id=e['episode_id'],task_id=p['trials'][0]['task_id'],domain=p['domain'],
            launched=True,model_started=(d/'started.json').exists(),submitted=result.get('submitted',False),
            plan_sha256=e['plan_sha256'],result_sha256=sha(d/'result.json'),
            terminal_reward=(result.get('terminal') or {}).get('reward'),terminal_category=(result.get('terminal') or {}).get('category'),
            heldout_reward=(result.get('reserved_evaluation') or {}).get('reward'),
            error=result.get('error'),audited=False,tokens=result.get('reported_tokens',0),actions=result.get('actions'),edits=result.get('edits'),public_tests=result.get('public_test_calls'))
        if row['model_started']:
            target=out/('exchange-%d'%i);x=export(e['plan'],d,target)
            exports.append(dict(directory=target.name,manifest_sha256=sha(target/'manifest.json'),records=x['records'],started_records=x['started_records']))
            if x['records']==1:
                b=analyze(d);save(out/('behavior-%d.json'%i),b);r=read(target/'training/rollouts.jsonl');ev=read(target/'evaluation/heldout.jsonl')
                c=r['resources'];grades=c['grade_costs_training']+([ev['cost']] if ev['cost'] else [])
                row.update(audited=True,rejected_calls=b['rejected_calls'],public_verdicts=[x['verdict'] for x in b['public_tests']],
                    final_public_verdict=b['final_public_verdict'],final_source_sha256=b['final_source_sha256'],
                    delivered_public_feedback=sum(t['model_receipt_confirmed'] for t in b['public_tests']),
                    episode_wall_seconds=c['wall_seconds'],model_step_wall_seconds=c['model_step_wall_seconds'],
                    compile_attempts=sum(g['compile_attempts'] for g in grades),simulation_attempts=sum(g['simulation_attempts'] for g in grades),
                    compile_seconds=sum(g['compile_wall_seconds'] or 0 for g in grades),simulation_seconds=sum(g['simulation_wall_seconds'] or 0 for g in grades),
                    missing_compile_time_records=sum(g['compile_wall_seconds'] is None for g in grades),missing_simulation_time_records=sum(g['simulation_wall_seconds'] is None for g in grades))
                uses.append(dict(trial_id=e['episode_id'],labels=use_labels(b),evidence='behavior-%d.json'%i,
                    training_eligibility=None,heldout_used=False,posthoc_candidate_grades_used=False))
        rows.append(row)
    summary=dict(schema='material-cohort-report-v1',design_sha256=sha(designfile),batch_result_sha256=sha(runs/'results.json'),
        planned=len(design['episodes']),launched=len(rows),model_started=sum(r['model_started'] for r in rows),
        audited=sum(r['audited'] for r in rows),submitted=sum(r['submitted'] for r in rows),stopped_reason=actual['stopped_reason'],
        terminal_rewards=[r['terminal_reward'] for r in rows],heldout_rewards_separate=[r['heldout_reward'] for r in rows],
        reported_tokens=sum(r['tokens'] for r in rows),observed_execution_seconds=actual['observed_execution_seconds'],
        compile_attempts=sum(r.get('compile_attempts',0) for r in rows),simulation_attempts=sum(r.get('simulation_attempts',0) for r in rows),
        compile_seconds=sum(r.get('compile_seconds',0) for r in rows),simulation_seconds=sum(r.get('simulation_seconds',0) for r in rows),
        operator_stop_sha256=sha(operator_stop) if operator_stop else None,api_currency_cost=None,trials=rows,exports=exports,
        scope='All launched trials retained. Tool costs from audited grades only; missing times marked per trial. Model step time is SDK event timing, not provider compute time. Heldout separate; no posthoc RTL grading or training-benefit claim.')
    save(out/'summary.json',summary);save(out/'data-uses.json',dict(records=uses,scope='Evidence labels, not demonstrated training value; no heldout-based selection.'))
    save(out/'manifest.json',dict(schema='material-cohort-evidence-v1',files={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()},reporter_sha256=sha(__file__),new_model_calls=0,new_eda_calls=0))
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('design','runs','out'):p.add_argument(n)
    p.add_argument('--operator-stop')
    a=p.parse_args();print(json.dumps(report(a.design,a.runs,a.out,a.operator_stop),indent=2))

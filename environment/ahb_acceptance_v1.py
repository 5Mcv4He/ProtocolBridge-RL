"""Real finite-AHB adapter/session acceptance; no model inference or admission."""
import argparse
import json
import time
from pathlib import Path
from environment.package_session import Session
from environment.ahb_backend_v1 import Backend,ROOT,ADAPTER_FILES,read,sha,save

SOURCES=sorted(set(ADAPTER_FILES+['environment/ahb_acceptance_v1.py','environment/package_session.py','environment/artifact_task/session_v4.py']))
CHECKS={'initial_rejected','reference_public_pass','candidate_feedback_identity','third_test_not_executed',
        'forbidden_files','submission_identity','closed_after_submit','terminal_requires_solver_stop',
        'terminal_real_pass','heldout_real_pass','private_results_not_feedback','source_policy_before_deployment',
        'total_action_budget','recover_same_job_without_regrading','three_input_roles'}


def run(package,config,input_plan,out):
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    package=Path(package).resolve();plan=read(input_plan)
    b=Backend(package,sha(package/'manifest.json'),config,plan['inputs'],plan['seeds'])
    reference=package/'controls/reference_direct.sv'
    save(out/'freeze.json',dict(schema='ahb-adapter-session-freeze-v1',sources={n:sha(ROOT/n) for n in SOURCES},
        package_manifest_sha256=b.manifest_sha256,config_sha256=b.config_sha256,inputs=plan['inputs'],
        input_sha256=b.input_sha256,seeds=b.seeds,reference_sha256=sha(reference),model_inference_requests=0,
        max_actual_grades=4,max_actions=20,max_tests=2))
    work=out/'work';work.mkdir()
    for name,source in [('spec.md',package/'spec.md'),('bridge.sv',package/'workspace/bridge.sv')]:
        (work/name).write_bytes(source.read_bytes())
    checks,calls=[],[];error=None;start=time.monotonic()
    def check(name,passed):
        checks.append(dict(name=name,passed=bool(passed)));save(out/'checks.json',checks);print(json.dumps(checks[-1]),flush=True)
        if not passed:raise RuntimeError('Failed mechanism '+name)
    def grade(source,dest,phase):
        r=b.grade(source,dest,phase)
        calls.append(dict(phase=phase,source_sha256=sha(source),out=str(dest.relative_to(out)),reward=r['reward'],category=r['category'],result_sha256=sha(dest/'result.json')))
        save(out/'grade-calls.json',calls);return r
    s=Session(b.task,work,out/'session',grade,20,2)
    try:
        s.handle(dict(tool='read',file='spec.md'));s.handle(dict(tool='read',file='bridge.sv'))
        first=s.handle(dict(tool='test'));check('initial_rejected',first['status']=='FAIL' and calls[-1]['reward']==0)
        s.handle(dict(tool='edit',content=reference.read_text()));public=s.handle(dict(tool='test'))
        check('reference_public_pass',public['status']=='PASS' and public['source_sha256']==sha(reference))
        check('candidate_feedback_identity',first['source_sha256']!=public['source_sha256'] and s.trace[2]['observation']['source_sha256']==first['source_sha256'])
        check('third_test_not_executed',s.handle(dict(tool='test')).get('reason')=='test_budget_exhausted' and len(calls)==2)
        check('forbidden_files',all(s.handle(dict(tool='read',file=f)).get('reason')=='file_not_allowed' for f in ('../contract.json','controls/reference_direct.sv','inputs/terminal.json','grade.py')))
        s.handle(dict(tool='submit'));submitted=s.out/'submission/bridge.sv'
        check('submission_identity',sha(submitted)==sha(reference))
        check('closed_after_submit',s.handle(dict(tool='edit',content='late')).get('reason')=='episode_closed' and sha(submitted)==sha(reference))
        try:s.finalize(False)
        except ValueError:refused=True
        else:refused=False
        check('terminal_requires_solver_stop',refused and len(calls)==2)
        trace=json.loads(json.dumps(s.trace));terminal=s.finalize(True);save(out/'terminal.json',terminal)
        check('terminal_real_pass',terminal['reward']==1 and terminal['evaluation_role']=='terminal')
        heldout=grade(submitted,out/'heldout','heldout');save(out/'heldout.json',heldout)
        check('heldout_real_pass',heldout['reward']==1 and heldout['evaluation_role']=='heldout')
        check('private_results_not_feedback',s.trace==trace and all(set(r['observation'])<={'status','category','source_sha256','remaining_test_calls'} for r in s.trace if r['action'].get('tool')=='test' and r['executed']))
        invalid=out/'invalid.sv';invalid.write_text('module bridge; initial $finish; endmodule\n')
        r=b.grade(invalid,out/'invalid-result','public')
        check('source_policy_before_deployment',r['reward'] is None and r['category']=='invalid_submission' and not (out/'invalid-result/deployment.json').exists())
        budget=Session(b.task,work,out/'budget-session',grade,20,2)
        for _ in range(21):last=budget.handle(dict(tool='read',file='spec.md'))
        check('total_action_budget',budget.actions==20 and last.get('reason')=='episode_closed' and len(calls)==4)
        original=read(out/'heldout/job.json');recovered=b.collect(out/'heldout')
        check('recover_same_job_without_regrading',recovered==heldout and read(out/'heldout/job.json')==original)
        check('three_input_roles',[c['phase'] for c in calls]==['public','public','terminal','heldout'] and len(set(b.input_sha256.values()))==3)
    except Exception as e:error=type(e).__name__+': '+str(e)[:200]
    passed=error is None and len(checks)==len(CHECKS) and {r['name'] for r in checks}==CHECKS and all(r['passed'] for r in checks)
    result=dict(schema='ahb-adapter-session-acceptance-v1',passed=passed,error=error,checks=checks,grade_calls=calls,
                model_inference_requests=0,runtime_admitted=False,freeze_sha256=sha(out/'freeze.json'),wall_seconds=time.monotonic()-start)
    save(out/'result.json',result);return result

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('package','config','input_plan','out'):p.add_argument(name)
    a=p.parse_args();r=run(a.package,a.config,a.input_plan,a.out);print(json.dumps(r));raise SystemExit(0 if r['passed'] else 1)

"""Exercise real public failure, edit, positive, submit, terminal and held-out paths."""
import argparse
import secrets
import time
from pathlib import Path

from environment.package_session import Session
from environment.ahb_router_backend_v1 import Backend,ROOT,ADAPTER_FILES,read,save,sha,derive,require
from task_families.ahb_router_v1.audit import audit

SOURCES=sorted(set(ADAPTER_FILES+['environment/ahb_router_acceptance_v1.py',
    'environment/package_session.py','environment/artifact_task/session_v4.py','task_families/ahb_router_v1/audit.py']))


def run(controls,config,out):
    controls=Path(controls).resolve()
    verified=audit(controls,config)
    p=controls/'package'
    out=Path(out).resolve()
    out.mkdir(parents=True,exist_ok=False)
    start=time.monotonic()
    seeds={k:secrets.randbelow(2**31) for k in ('public','terminal','heldout')}
    inputs={}
    for k,value in derive(verified['contract'],seeds).items():
        path=out/(k+'-input.json')
        save(path,value)
        inputs[k]=str(path)
    save(out/'inputs.json',dict(inputs=inputs,seeds=seeds))
    b=Backend(p,verified['manifest_sha256'],config,inputs,seeds)
    work=out/'work'
    work.mkdir()
    (work/'spec.md').write_bytes((p/'spec.md').read_bytes())
    (work/'bridge.sv').write_bytes((p/'workspace/bridge.sv').read_bytes())
    reference=p/'controls/reference_registered.sv'
    freeze=dict(schema='routed-session-plan-v1',controls=str(controls),controls_sha256=verified['archive_sha256'],
                sources={n:sha(ROOT/n) for n in SOURCES},config_sha256=sha(config),
                package_sha256=b.manifest_sha256,inputs=b.input_sha256,reference_sha256=sha(reference),
                models=0,max_compiles=4,max_simulations=4*(2+3*len(b.contract['windows'])),
                max_actions=20,max_public_tests=2,concurrency=1,max_grade_seconds=2100,
                stop='First unexpected classification or source mismatch. Do not retry a started call.')
    save(out/'freeze.json',freeze)
    calls=[]
    def grade(source,dest,role):
        require(len(calls)<4 and role==('public','public','terminal','heldout')[len(calls)],'Unexpected execution')
        require(all(sha(ROOT/n)==v for n,v in freeze['sources'].items()),'Changed controller')
        calls.append(dict(role=role,out=str(dest.relative_to(out)),source_sha256=sha(source)))
        save(out/'calls.json',calls)
        r=b.grade(source,dest,role)
        calls[-1].update(reward=r['reward'],category=r['category'],sha256=sha(dest/'result.json'))
        save(out/'calls.json',calls)
        return r
    s=Session(b.task,work,out/'session',grade,20,2)
    for name in ('spec.md','bridge.sv'):
        require(s.handle(dict(tool='read',file=name))['content']==(work/name).read_text(),'Wrong visible source')
    for name in ('../contract.json','controls/reference_direct.sv','terminal-input.json','grade.py'):
        require(s.handle(dict(tool='read',file=name)).get('reason')=='file_not_allowed','Unexpected read')
    bad=s.handle(dict(tool='test'))
    require(bad['status']=='FAIL' and bad['category']=='transaction_functional_error' and
            bad['source_sha256']==sha(p/'workspace/bridge.sv'),'Initial functional witness missing')
    edit=s.handle(dict(tool='edit',content=reference.read_text()))
    require(edit['source_sha256']==freeze['reference_sha256'],'Edit mismatch')
    good=s.handle(dict(tool='test'))
    require(good['status']=='PASS' and good['source_sha256']==sha(reference),'Positive not verified')
    require(s.handle(dict(tool='test')).get('reason')=='test_budget_exhausted' and len(calls)==2,'Unexpected test')
    require(s.handle(dict(tool='submit'))['source_sha256']==sha(reference),'Submission mismatch')
    require(s.handle(dict(tool='edit',content='late')).get('reason')=='episode_closed','Late edit')
    try:
        s.finalize(False)
    except ValueError:
        pass
    else:
        raise ValueError('Terminal before stop')
    trace=read(s.out/'trace.json')
    require(s.finalize(True)['reward']==1,'Terminal failed')
    submitted=s.out/'submission/bridge.sv'
    require(sha(submitted)==sha(reference) and grade(submitted,out/'heldout','heldout')['reward']==1,
            'Held-out failed')
    require(s.trace==trace and all(set(x)=={'status','remaining_test_calls','source_sha256','category'}
                                  for x in (bad,good)), 'Visible feedback changed')
    invalid=out/'invalid.sv'
    invalid.write_text('module bridge; initial $finish; endmodule')
    require(b.grade(invalid,out/'invalid','public')['category']=='invalid_submission' and
            not (out/'invalid/deployment.json').exists(),'Invalid deployed')
    limit=Session(b.task,work,out/'budget-session',grade,20,2)
    for _ in range(21):
        last=limit.handle(dict(tool='read',file='spec.md'))
    require(limit.actions==20 and last.get('reason')=='episode_closed','Action budget')
    require(b.collect(out/'heldout')==read(out/'heldout/result.json'),'Recovery mismatch')
    save(out/'result.json',dict(schema='routed-session-v1',passed=True,admitted=False,
         freeze_sha256=sha(out/'freeze.json'),calls=calls,wall_seconds=time.monotonic()-start))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('controls','config','out'):
        parser.add_argument(name)
    run(**vars(parser.parse_args()))

"""Reconstruct the deterministic Session from archived grades, without new calls."""
import argparse
import json
from pathlib import Path

from environment.ahb_router_acceptance_v1 import SOURCES, ROOT, Backend, audit, read, sha, require


def replay(directory,config):
    d=Path(directory)
    f=read(d/'freeze.json')
    r=read(d/'result.json')
    iv=read(d/'inputs.json')
    controls=Path(f['controls'])
    functional=audit(controls,config)
    p=controls/'package'
    b=Backend(p,functional['manifest_sha256'],config,iv['inputs'],iv['seeds'])
    require(f['schema']=='routed-session-plan-v1' and f['config_sha256']==sha(config)
            and f['sources']=={k:sha(ROOT/k) for k in SOURCES}
            and f['inputs']==b.input_sha256 and f['controls_sha256']==functional['archive_sha256']
            and f['package_sha256']==b.manifest_sha256 and f['models']==0 and f['max_compiles']==4
            and f['max_simulations']==4*(2+3*len(b.contract['windows']))
            and f['max_actions']==20 and f['max_public_tests']==2 and f['concurrency']==1
            and f['max_grade_seconds']==2100,'Mismatched session freeze')
    require(r['schema']=='routed-session-v1' and r['passed'] is True and r['admitted'] is False and
            r['freeze_sha256']==sha(d/'freeze.json') and r['calls']==read(d/'calls.json') and len(r['calls'])==4,
            'Incomplete session')
    s=d/'session'
    reference=p/'controls/reference_registered.sv'
    h=sha(reference)
    starter=sha(p/'workspace/bridge.sv')
    require(starter!=h==f['reference_sha256']==sha(s/'candidate-08.sv')==sha(s/'submission/bridge.sv')
            and h==sha(d/'work/bridge.sv'),'Submission binding changed')
    def event(file):
        return dict(tool='read',file=file)
    actions=[event(n) for n in ('spec.md','bridge.sv','../contract.json','controls/reference_direct.sv',
                                'terminal-input.json','grade.py')]
    actions += [dict(tool='test'),dict(tool='edit',content=reference.read_text()),
                dict(tool='test'),dict(tool='test'),dict(tool='submit')]
    observations=[dict(file='spec.md',content=(p/'spec.md').read_text()),
                  dict(file='bridge.sv',content=(p/'workspace/bridge.sv').read_text())]
    observations += [dict(status='REJECTED',reason='file_not_allowed')]*4
    observations += [dict(status='FAIL',source_sha256=starter,category='transaction_functional_error',remaining_test_calls=1),
                     dict(status='EDITED',source_sha256=h),
                     dict(status='PASS',source_sha256=h,category='pass',remaining_test_calls=0),
                     dict(status='REJECTED',reason='test_budget_exhausted'),
                     dict(status='SUBMITTED',source_sha256=h)]
    expected=[dict(action_index=i+1,action=a,executed=o.get('status')!='REJECTED',observation=o,
                   observation_delivered=False) for i,(a,o) in enumerate(zip(actions,observations))]
    require(read(s/'trace.json')==expected,'Action order, exposure or candidate binding changed')
    budget=read(d/'budget-session/trace.json')
    require(len(budget)==20 and all(x['action']==actions[0] for x in budget),'Budget trace mismatch')
    invalid=read(d/'invalid/result.json')
    require(invalid['category']=='invalid_submission' and invalid['reward'] is None and
            invalid['source_sha256']==sha(d/'invalid.sv') and not (d/'invalid/deployment.json').exists(),
            'Invalid delivery reached execution')
    grades=[]
    for i,(role,name) in enumerate([('public','session/public-07'),('public','session/public-09'),
                                    ('terminal','session/terminal'),('heldout','heldout')]):
        q=d/name
        call=r['calls'][i]
        v=read(q/'result.json')
        a=b.replay(q,role)
        actual=read(q/'evidence/grade/result.json')
        require(v==dict(actual,audit=a,evidence_sha256=sha(q/'evidence.tgz'),
                        package_manifest_sha256=b.manifest_sha256,input_sha256=b.input_sha256[role]),
                'Local result not supported by archive')
        source=starter if i==0 else h
        require(call==dict(role=role,out=name,source_sha256=source,reward=int(i>0),
                           category='pass' if i else 'transaction_functional_error',sha256=sha(q/'result.json'))
                and v['reward']==call['reward'] and v['category']==call['category'] and
                v['source_sha256']==source and v['evaluation_role']==role,'Wrong outcome or call identity')
        grades.append(dict(role=role,source_sha256=source,archive_sha256=v['evidence_sha256'],
                           input_sha256=b.input_sha256[role],reward=v['reward'],category=v['category'],
                           compile_seconds=v['compile']['wall_seconds'],simulations=len(v['runs']),
                           simulation_seconds=sum(x['execution']['wall_seconds'] for x in v['runs']),
                           toolchain=a['toolchain']))
    return dict(schema='routed-session-review-v1',task_id=b.contract['task_id'],sources=f['sources'],
                review_sha256=sha(__file__),freeze_sha256=sha(d/'freeze.json'),
                controls_archive_sha256=f['controls_sha256'],trace_sha256=sha(s/'trace.json'),
                model_calls=0,admitted=False,wall_seconds=r['wall_seconds'],grades=grades)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory')
    parser.add_argument('config')
    print(json.dumps(replay(**vars(parser.parse_args())),indent=2))

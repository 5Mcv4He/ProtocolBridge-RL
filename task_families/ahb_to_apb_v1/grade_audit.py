"""Recompute a grading verdict from frozen artifacts and actual simulator logs."""
import json
from pathlib import Path
from .grade import SOURCES, HERE, SCENARIOS, sha, source_policy
from .grade_inputs import validate_input, vector_text
from .grade_tb import render
from .grade_results import compile_result, simulation_result
from task_families.router_v3.toolchain import observed


def audit(out, contract, value, candidate_sha256):
    out=Path(out);validate_input(contract,value)
    read=lambda p:json.loads(Path(p).read_text())
    r=read(out/'result.json')
    if (r.get('schema')!='ahb-independent-grade-v1' or r['task_id']!=contract['task_id']
            or r['evaluation_role']!=value['role'] or r['source_sha256']!=candidate_sha256
            or sha(out/'candidate.sv')!=candidate_sha256
            or r['sources']!={name:sha(HERE/name) for name in SOURCES}):
        raise ValueError('Grading identity or complete source inventory differs')
    if r['category']=='invalid_submission':
        try:reason=source_policy((out/'candidate.sv').read_text())
        except UnicodeDecodeError:reason='invalid_encoding'
        if reason!=r.get('reason') or r['reward'] is not None or r['verification_complete'] or r['runs'] or 'compile' in r or (out/'build').exists():
            raise ValueError('Invalid submission was not rejected before execution')
        return dict(status='audited',reward=None,category='invalid_submission',actual_simulations=0)
    names={'candidate.sv','contract.json','input.json','vectors.txt','tb.sv','config.json','environment_entry'}
    if set(r.get('inputs',{}))!=names:
        raise ValueError('No complete execution identity; infrastructure requires separate evidence')
    if any(sha(out/name)!=h for name,h in r['inputs'].items() if name!='environment_entry'):
        raise ValueError('Execution artifact changed')
    if (read(out/'contract.json')!=contract or read(out/'input.json')!=value
            or (out/'vectors.txt').read_text()!=vector_text(value)
            or (out/'tb.sv').read_text()!=render(len(value['vectors']))):
        raise ValueError('Actual checker or input differs')
    comp=r['compile'];log=(out/'compile.log').read_text(errors='replace')
    if sha(out/'compile.log')!=comp['log_sha256']:raise ValueError('Compile evidence changed')
    if comp['exit_code']:
        projected=compile_result(log,comp['exit_code'])
        if r['runs']:raise ValueError('Simulation after failed compilation')
    else:
        if not r.get('binary_sha256') or not r['runs'] or len(r['runs'])>len(SCENARIOS):
            raise ValueError('Missing bounded runtime identity')
        runtime=None
        for index,row in enumerate(r['runs']):
            phase,pipeline=SCENARIOS[index]
            if (row['reset_phase'],row['pipeline'])!=(phase,pipeline) or row['label']!='sim-reset-%d-pipeline-%d'%(phase,pipeline):
                raise ValueError('Unexpected or duplicated execution scenario')
            path=out/(row['label']+'.log');log=path.read_text(errors='replace')
            if sha(path)!=row['execution']['log_sha256']:raise ValueError('Simulation evidence changed')
            identity=observed(log)
            if runtime is not None and identity!=runtime:raise ValueError('Toolchain changed within grade')
            runtime=identity
            projected=simulation_result(log,row['execution']['exit_code'],value,phase,pipeline)
            if projected!=row['verdict']:raise ValueError('Logged result does not support verdict')
            if projected['reward']!=1 and index!=len(r['runs'])-1:raise ValueError('Execution continued after failed qualification')
        if projected['reward']==1 and len(r['runs'])!=len(SCENARIOS):raise ValueError('Incomplete successful verification')
    if any(r[k]!=projected[k] for k in ('reward','category','verification_complete')):
        raise ValueError('Terminal verdict differs from executed evidence')
    return dict(status='audited',reward=r['reward'],category=r['category'],actual_simulations=len(r['runs']),
                toolchain=runtime if not comp['exit_code'] else None)

"""Recompute a frozen register grade from submitted bytes and execution logs."""
import hashlib,json
from pathlib import Path
from task_families.apb_register_v1.verification import config_sv,anchors_sv
from task_families.apb_register_v2.results import compile_result,simulation_result
from task_families.router_v3.toolchain import observed

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
ROOT=Path(__file__).resolve().parents[2]

def audit(directory,contract,role_input,candidate_hash,configuration_hash,environment_hash):
    d=Path(directory);r=read(d/'result.json')
    if r.get('source_sha256')!=candidate_hash or r.get('grader_sha256')!=sha(Path(__file__).with_name('campaign.py')):
        raise ValueError('Candidate or grader identity differs')
    if 'compile_exit' not in r:
        if r.get('reward') is not None or r.get('verification_complete') is not False or r.get('category') not in ('infrastructure_error','infrastructure_timeout'):
            raise ValueError('Missing execution cannot establish candidate correctness')
        return dict(complete=False,scope='No completed compilation; infrastructure classification only',toolchain=None)
    vectors=''.join('%d %08x %08x %x\n'%tuple(x) for x in role_input['vectors'])
    if sha(d/'candidate.sv')!=candidate_hash or (d/'vectors.txt').read_text()!=vectors or r.get('input_sha256')!=sha(d/'vectors.txt'):
        raise ValueError('Executed candidate or stimulus differs')
    if sha(d/'tb.sv')!=sha(Path(__file__).with_name('tb.sv.in')) or (d/'register_config.svh').read_text()!=config_sv(contract) or (d/'oracle_anchors.svh').read_text()!=anchors_sv(contract):
        raise ValueError('Executed checker differs from independent contract')
    if r.get('contract_sha256')!=hashlib.sha256(json.dumps(contract,sort_keys=True).encode()).hexdigest() or r.get('variant')!=0:
        raise ValueError('Wrong contract or control-bank selection')
    toolchain=None
    if r['compile_exit']:
        projected=compile_result((d/'compile.log').read_text(),r['compile_exit'])
    else:
        b=read(d/'backend.json')
        if b.get('compiled') is not True or not isinstance(b.get('binary_sha256'),str) or len(b['binary_sha256'])!=64:
            raise ValueError('Missing compiled artifact binding')
        expected={n:sha(d/n) for n in ('candidate.sv','tb.sv','register_config.svh','oracle_anchors.svh')}
        expected.update(environment_entry=environment_hash,configuration=configuration_hash,grader=r['grader_sha256'])
        if b.get('inputs')!=expected:raise ValueError('Compiled dependency differs')
        if 'simulation_exit' not in r:
            if r.get('reward') is not None or r.get('verification_complete') is not False or r.get('category') not in ('infrastructure_error','infrastructure_timeout'):
                raise ValueError('Missing simulation cannot establish a verdict')
            return dict(complete=False,scope='Simulation incomplete',toolchain=None)
        log=(d/'simulation.log').read_text()
        rows=role_input['vectors'];transfers=sum(x[0]!=2 for x in rows);resets=1+sum(x[0]==2 for x in rows)
        projected=simulation_result(log,r['simulation_exit'],transfers,resets,transfers*contract['wait_cycles'],len(contract['registers']))
        # Infrastructure can fail before VCS emits a banner. It remains null;
        # candidate verdicts require an unambiguous observed runtime identity.
        if projected['reward'] is not None:
            toolchain=observed(log)
    if any(r.get(k)!=v for k,v in projected.items()):raise ValueError('Stored grade differs from actual log projection')
    return dict(complete=True,toolchain=toolchain,projected=projected,source_sha256=candidate_hash,
        scope='Execution and verdict consistency, not oracle completeness')

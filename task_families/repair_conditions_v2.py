"""Project a witnessed checker or bridge fault into a native repair view.

No new base contracts. Agent-visible inputs are restricted to the published
specification and the faulty artifact. A grade always uses the original task.
"""
from pathlib import Path
import json
import re

from environment.frozen_eda_job_v1 import sha
from research.evaluation_inventory import finite, read

ROOT = Path(__file__).resolve().parents[1]
FIFO = 'fifo_checker_d5_v1'
REG = 'register_checker_w1c_v1'
BRIDGE = 'a2p_byte_offset_v1'
FAULTS = {
    FIFO: {'exchange': 'reject_full_exchange', 'sticky': 'clear_error_on_idle',
           'identity': 'compare_new_id', 'occupancy': None},
    REG: {'status': 'wrong_update', 'event': 'ignore_event_valid'},
    BRIDGE: {'offset': 'address_identity', 'strobe': 'lost_strobe',
             'error': 'lost_error', 'reset': 'reset_preserves_access', 'history': None},
}
CATEGORIES = {'transition_mismatch', 'transaction_functional_error', 'protocol_timing_error'}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def observed_address(log):
    """Allow only the address pair from the first typed public mismatch."""
    for line in log.splitlines():
        if not line.startswith('UVM_ERROR '):
            continue
        found = re.search(r'\[PB_FUNCTION\] APB mapping mismatch id=\d+ addr=([0-9a-fA-F]{8})/([0-9a-fA-F]{8}) write=[01]/[01] strobe=[0-9a-fA-F]/[0-9a-fA-F]$', line)
        require(found is not None and found[1] != found[2], 'Expected a concrete address error first')
        return ' Observed APB address 0x%s, expected 0x%s.' % found.groups()
    raise ValueError('No witnessed address mismatch')


def bridge_context(freeze):
    from environment.native_tools.run_history_repair_v1 import unchanged, load
    from environment.material_consumer_qualification_v1 import validate
    p = read(freeze)
    r, = p['trials']
    require(unchanged(p) and r['task_id'] == BRIDGE and p['domain']=='ahb_to_apb_v1', 'Wrong base')
    for f in ('config','consumer_qualification'):
        require(sha(p[f]) == p[f+'_sha256'], 'Dependency drift')
    require(sha(r['admission'])==r['admission_sha256'], 'Admission changed')
    profile = load(p['domain'])
    a = profile.validate(r['admission'],p['config'])
    validate(p['consumer_qualification'],p['config'],p['domain'])
    backend = profile.Backend(a['package'],a['package_manifest_sha256'],p['config'],r['inputs'],r['seeds'])
    require(backend.input_sha256 == r['input_sha256'] and a['task_id']==BRIDGE, 'Role or task changed')
    return a, backend


def derive(base, fault, *, freeze=None, episode=None, values=False):
    control = FAULTS[base][fault]
    require(not values or fault=='history','Feedback applies only to historical public starter')
    extra = ''
    witness_digest = None
    if base == BRIDGE:
        a, backend = bridge_context(freeze)
        package = Path(a['package'])
        filename = 'bridge.sv'
        admission = sha(read(freeze)['trials'][0]['admission'])
        if control:
            src = package/'controls'/(control+'.sv')
            hit, = [x for x in a['control_audit']['rows'] if x['name']==control]
            result = dict(hit['verdict'],source_sha256=hit['source_sha256'])
        else:
            from task_families.historical_repair_v1 import witness
            p = read(freeze)
            r, = p['trials']
            _, _, w = witness(episode,'public-06',r['admission'],p['config'])
            d = Path(episode)/'session/public-06'
            witness_digest = w['result_sha256']
            src = d/'candidate.sv'
            result = read(d/'result.json')
            require(result['evaluation_role']=='public' and result['input_sha256']==backend.input_sha256['public'],
                    'Public diagnostic input mismatch')
            extra = '\nThe initial public run reported '+result['category']+'.'
            if values:
                extra += observed_address((d/'evidence/grade/sim-reset-0-pipeline-0.log').read_text())
    else:
        task = next(x for x in finite() if x['task_id']==base)
        package = ROOT/'tasks'/base
        filename = task['deliverable']
        admission = sha(task['quality_evidence'])
        quality = read(task['quality_evidence'])
        require(quality['accepted'] and all(sha(x)==h for x,h in quality['source_files'].items()),'Checker qualification drift')
        if control:
            src = package/'controls'/(control+'.sv')
            hit, = [x for x in quality['checks'] if x['task_id']==base and x['phase']=='public' and x['control']==control and x['accepted']]
            result = hit['result']
        else:
            from scripts.check_native_replay_v4 import check
            require(check(episode)['accepted'],'Historical replay failed')
            src = Path(episode)/'session/candidate-05.sv'
            evidence = Path(episode)/'session/public-06/result.json'
            result = read(evidence)
            witness_digest = sha(evidence)
            require(result['phase']=='public' and result['task_id']==base,'Wrong FIFO witness')
    require(result['source_sha256']==sha(src) and result['reward']==0 and result['category'] in CATEGORIES,
            'Need an actual functional or timing witness')
    spec = (package/'spec.md').read_text().rstrip()+'\n\n## Repair delivery\n\nRepair the supplied implementation. All requirements above still apply.'+extra+'\n'
    ident = 'rc2_'+fault+('_values' if values else '')+'_v1'
    meta = dict(task_id=ident,base_task_id=base,deliverable=filename,condition='repair-view-v2',
                origin='qualified_control' if control else 'model_edit',control=control,
                possible_multiple_faults=not control,target=fault,initial_sha256=sha(src),
                witness_sha256=witness_digest or admission,
                witness=result['category'],base_qualification_sha256=admission,
                base_spec_sha256=sha(package/'spec.md'),feedback='public_address_pair' if values else 'category')
    return meta, spec, src.read_bytes()


def materialize(*args, **kwargs):
    meta, spec, data = derive(*args, **kwargs)
    d = ROOT/'tasks'/meta['task_id']
    (d/'workspace').mkdir(parents=True,exist_ok=False)
    (d/'workspace'/meta['deliverable']).write_bytes(data)
    (d/'spec.md').write_text(spec)
    (d/'task.json').write_text(json.dumps(meta,indent=2)+'\n')
    return d

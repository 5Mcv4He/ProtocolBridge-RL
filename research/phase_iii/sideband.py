"""A sampled admission boundary with a constrained candidate-only logic probe."""
from copy import deepcopy
from itertools import permutations
from pathlib import Path
import json
from task_families.sampled_service import verify
from .exchange import v,require,fingerprint

EDGE = 'service_boundary_difference'
PROBE = 'service_boundary_probe'
LABELS = ('fast_assumed','management','both')


def allocation():
    for i,c in enumerate(verify.cat.family()):
        for j,label in enumerate(LABELS):
            raw = verify.cat.program(c,label)
            key = dict(task=c.name,kind=c.kind,variant=c.variant,origin=label,
                       spec=fingerprint(c.spec()),initial=fingerprint(raw),
                       verifier=v.api.digest(verify.identity()))
            for k,arm in enumerate(list(permutations('AEP'))[(i+2*j)%6]):
                yield dict(key,condition=v.api.digest(key),trial=f'enable-{i}-{j}-{k}',arm=arm,
                           limits=vars(v.Limits(4,False)),
                           feedback={'A':'category','E':EDGE,'P':PROBE}[arm])


def materialize(slot,root,prefix=None):
    c = verify.cat.Contract(slot['kind'],slot['variant'])
    require(slot['origin'] in LABELS and slot['task']==c.name,'Unknown start')
    data = {'spec.md':c.spec(),'policy.sv':verify.cat.program(c,slot['origin'])}
    require(fingerprint(data['spec.md'])==slot['spec'] and fingerprint(data['policy.sv'])==
            slot['initial'] and slot['verifier']==v.api.digest(verify.identity()),'Wrong binding')
    folder = root/slot['condition']
    folder.mkdir(parents=True,exist_ok=True)
    files = {}
    for name,text in data.items():
        f = folder/name
        if not f.exists():
            f.write_bytes(text.encode())
        require(f.read_bytes()==text.encode(),'Changed material')
        files[name] = f
    return dict(task_id=c.name,deliverable='policy.sv'),files,verify.Grader(c,prefix),verify.Grader.replay


def request(body):
    doc = deepcopy(body)
    require(doc['tools']==v.api.tools('policy.sv') and doc['messages'][0]['role']=='user',
            'Unexpected tools')
    read = doc['tools'][0]['function']
    require(read['name']=='read','No read tool')
    read['parameters']['properties']['file'] = {'type':'string'}
    read['description'] = ('Read spec.md or policy.sv. Alternatively evaluate current policy.sv '
        'on one input by reading probe: followed by comma-separated high pin names.')
    doc['messages'][0]['content'] += (
        ' Up to four read actions can query your current logic on inputs of your choice. '
        'Use file="probe:pin1,pin2" listing input names driven high, without spaces or duplicates. '
        'Omitted inputs are low. Use "probe:" for all low. Returns only your outputs, '
        'no expected values. Each probe costs one action, no public test.')
    return doc


def sample(c,raw,word):
    """Pure evaluation of one user-specified vector. No reference or functional grade."""
    trees = verify.logic.parse(raw,c.inputs,c.outputs)
    bits = dict(zip(c.inputs,word,strict=True))
    return dict(inputs=bits,observed={n:verify.logic.evaluate(t,bits)
                                      for n,t in zip(c.outputs,trees,strict=True)})


def probe(c,src,query):
    if len(query)>144:
        return dict(status='REJECTED',reason='bad_probe')
    fields = query[6:].split(',') if query[6:] else []
    if len(set(fields))!=len(fields) or not set(fields)<=set(c.inputs):
        return dict(status='REJECTED',reason='bad_probe')
    try:
        state = sample(c,src.read_bytes(),tuple(int(k in fields) for k in c.inputs))
    except verify.logic.Invalid:
        return dict(status='REJECTED',reason='invalid_fragment')
    return dict(file=query,content=dict(source_sha256=v.sha(src),**state))


def attach(s,slot):
    c = verify.cat.Contract(slot['kind'],slot['variant'])
    extra = slot['feedback']==PROBE
    require(slot['feedback'] in (EDGE,PROBE) and s.actions==0 and s.filename=='policy.sv'
            and s.task['task_id']==c.name and (s.work/'spec.md').read_text()==c.spec()
            and not s.limits.status,'Wrong service')
    original = s.handle
    used = 0

    def handle(action):
        nonlocal used
        f = s.work/s.filename
        if (extra and not s.done and isinstance(action,dict) and set(action)=={'tool','file'}
                and action['tool']=='read' and isinstance(action['file'],str)
                and action['file'].startswith('probe:')):
            s.actions += 1
            used += 1
            z = (probe(c,f,action['file']) if used<=4 else
                 dict(status='REJECTED',reason='probe_budget_exhausted'))
            s.trace.append(dict(action_index=s.actions,action=action,executed='content' in z,
                                observation=z,observation_delivered=False))
            s.done = s.actions>=s.max_actions
            v.save(s.out/'trace.json',s.trace)
            return z
        z = original(action)
        if action==dict(tool='test') and z.get('status')=='FAIL':
            require(s.trace[-1]['observation'] is z and z['source_sha256']==v.sha(f)
                    and z['category']=='transition_mismatch','Unknown public discrepancy')
            src = f.read_bytes()
            first = min(verify.core.errors(c,src))
            edge = sample(c,src,tuple(map(int,format(first,'011b'))))
            path = s.out/f'public-{s.actions:02d}'/'result.json'
            if path.exists():
                record = v.read(path)
                obs = record['observation']
                require(record['evaluation_role']=='public' and record['source_sha256']==v.sha(f)
                        and obs['check']=='decision' and obs['index']==first
                        and int(obs['actual'])==verify.core.code(edge['observed'].values()),
                        'Public signal does not match simulation')
            z['edge'] = edge
            v.save(s.out/'trace.json',s.trace)
        return z
    s.handle = handle

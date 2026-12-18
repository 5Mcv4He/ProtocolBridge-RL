"""Public, revision-scoped viewer for the most recent failed service test."""
from itertools import permutations
from copy import deepcopy
from task_families.lin_service import contract, generate, verify, logic
from research.phase_ii import intervention as v
from research.phase_ii.audit import require

ON_REQUEST = 'read_first_service_edge_v1'
INLINE = 'inline_first_service_edge_v1'
NOTE = (' You may also read scope.json after a public FAIL on this revision for '
        'the input pins and your output values on the first mismatching edge. '
        'This optional view costs one action, no test. It expires on edit.')


def request(body):
    """Advertise only the virtual read. Preserve all earlier observations."""
    doc = deepcopy(body)
    require(doc['tools']==v.api.tools('policy.sv') and doc['messages'][0]['role']=='user',
            'Unexpected tool configuration')
    tool = doc['tools'][0]['function']
    require(tool['name']=='read','Unrecognized read tool')
    tool['parameters']['properties']['file']['enum'].append('scope.json')
    tool['description'] = 'Read spec.md, policy.sv or the last failed public edge in scope.json.'
    doc['messages'][0]['content'] += NOTE
    return doc


def allocation():
    for j in (0,1):
        for i,start in enumerate(generate.allocation(j)):
            # Rotate arms independently within the same start; all sessions are new.
            order = list(permutations('ARI'))[(i+j*3)%6]
            for k,arm in enumerate(order):
                yield dict(start,trial=f'scope-{j}-{i:02d}-{k}',arm=arm,
                           feedback={'A':'category','R':ON_REQUEST,'I':INLINE}[arm])


def view(c,raw):
    diff = verify.errors(c,raw)
    require(diff, 'No mismatch')
    i = min(diff)
    pins = tuple(map(int,format(i,'08b')))
    outputs = diff[i][1]
    return dict(index=i,inputs=dict(zip(c.inputs,pins)),observed=dict(zip(c.outputs,outputs)))


def attach(s,slot):
    policy = slot['feedback']
    c = contract.Contract(slot['kind'],slot['variant'])
    require(s.actions==0 and s.task['task_id']==c.name and (s.work/'spec.md').read_text()==c.spec()
            and s.filename=='policy.sv' and policy in (ON_REQUEST,INLINE)
            and not s.limits.status, 'Wrong service profile')
    original = s.handle
    pending = None

    def handle(action):
        nonlocal pending
        source = s.work/s.filename
        if policy==ON_REQUEST and action==dict(tool='read',file='scope.json') and not s.done:
            s.actions += 1
            if pending is not None and pending['source_sha256']==v.sha(source):
                obs = dict(file='scope.json',content=deepcopy(pending))
            else:
                obs = dict(status='REJECTED',reason='no_current_failed_public_test')
            s.trace.append(dict(action_index=s.actions,action=action,executed='content' in obs,
                                observation=obs,observation_delivered=False))
            s.done = s.actions>=s.max_actions
            v.save(s.out/'trace.json',s.trace)
            return obs
        obs = original(action)
        if obs.get('status')=='EDITED':
            pending = None
        if action==dict(tool='test') and obs.get('status')=='FAIL':
            h = v.sha(source)
            require(h==obs['source_sha256'] and obs['category']=='transition_mismatch'
                    and s.trace[-1]['observation'] is obs,'Scope binding drift')
            signal = view(c,source.read_bytes())
            path = s.out/f'public-{s.actions:02d}'/'result.json'
            if path.exists():
                result = v.read(path)
                edge = result['observation']
                require(result['evaluation_role']=='public' and result['source_sha256']==h
                        and edge['index']==signal['index'] and edge['check']=='decision'
                        and int(edge['actual'])==verify.code(signal['observed'].values()),
                        'Signal differs from public simulator')
            pending = dict(test=s.actions,source_sha256=h,edge=signal)
            if policy==INLINE:
                obs['scope'] = pending
                v.save(s.out/'trace.json',s.trace)
        return obs
    s.handle = handle

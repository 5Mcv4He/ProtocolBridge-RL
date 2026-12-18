"""A version-bound, read-only test instrument, compared to inline delivery."""
from copy import deepcopy
from random import Random

from . import atpg_suite, burst_suite
from .audio_suite import v, fingerprint, require

READ = 'read_first_service_edge_v1'  # Reuse Phase III's scope.json wire contract.
SUITES = {'pin':atpg_suite,'burst':burst_suite}
SEEDS = {'pin':66119,'burst':67119}


def allocation(label):
    cases = list(SUITES[label].allocation(4))
    rng = Random(SEEDS[label])
    rng.shuffle(cases)
    for i,base in enumerate(cases):
        arms = {'A':'category','B':'inline_measurement','C':READ}
        arms['D'] = 'inline_fault_map' if label=='pin' else 'category'
        for arm in rng.sample(list(arms),4):
            tests = 2 if label=='burst' and arm=='D' else 4
            yield dict(base,arm=arm,feedback=arms[arm],instrument=label,
                       limits=vars(v.Limits(tests,False)),trial=f'{label}-scope-{i:03d}-{arm}')


def request(slot,body):
    if slot['feedback']!=READ:
        return body
    spec = deepcopy(body)
    tool = spec['tools'][0]['function']
    name = 'patterns.json' if slot['instrument']=='pin' else 'target.sv'
    require(spec['tools']==v.api.tools(name) and tool['name']=='read','Tool drift')
    tool['parameters']['properties']['file']['enum'].append('scope.json')
    info = ('fault-free circuit responses on the supplied rows and pin coverage count'
            if name=='patterns.json' else 'the inputs and measured and expected outputs at the first failing edge')
    tool['description'] += ' Or read scope.json after a failed test.'
    spec['messages'][0]['content'] += (' After a FAIL public test, read scope.json for '+info+
        '. This optional read costs one action and no test. Any edit expires the measurement.')
    return spec


def measure(slot,text,index,observation):
    """No reference RTL, terminal files, other solutions or suggested stimuli."""
    label = slot['instrument']
    p = SUITES[label].inventory()[slot['task']]
    if label=='pin':
        a = atpg_suite
        rows = a.check.parse(p,text)
        category,wrong,mask = a.check.evaluate(p,rows)
        require(category!='pass','Passing response')
        detail = dict(fault_free=[p.read(x) for x,y in rows],
                      order='row order, left to right in declared pin order',
                      detected=mask.bit_count(),total=len(p.sites),mismatching_rows=wrong)
        if slot['arm']=='D':
            detail['undetected'] = [list(site) for j,site in enumerate(p.sites) if not mask>>j&1]
    else:
        require(label=='burst' and observation['status']=='counterexample'
                and observation['check']=='result','Missing functional mismatch')
        events = list(burst_suite.check.steps.trace(p,'public'))
        i = observation['index']
        require(0<=i<len(events),'Bad public edge')
        detail = dict(index=i,scope='public rising edge, zero-based',
                      inputs='rst flush clear wc wa wv wd mask rc ra rv rd',
                      rows=[list(row) for row,_ in events[max(i-4,0):i+1]],
                      order='writing reading checked[3:0] wrong[3:0] seen',
                      expected=observation['expected'],actual=observation['actual'])
    return dict(test=index,source_sha256=fingerprint(text),edge=detail)


def attach(s,slot,recorded=None):
    """Expire the pending instrument on every edit, including identical writes."""
    label = slot['instrument']
    raw = s.handle
    path = s.work/s.filename
    require(s.actions==0 and not s.limits.status and v.sha(path)==slot['initial']
            and v.sha(s.work/'spec.md')==slot['spec'] and s.task['task_id']==slot['task'],
            'Unbound start')
    pending = None
    if slot['feedback']=='category':
        return

    def use(action):
        nonlocal pending
        if slot['feedback']==READ and action==dict(tool='read',file='scope.json') and not s.done:
            s.actions += 1
            if pending is not None and pending['source_sha256']==v.sha(path):
                result = dict(file='scope.json',content=deepcopy(pending))
            else:
                result = dict(status='REJECTED',reason='no_current_failed_public_test')
            s.trace.append(dict(action_index=s.actions,action=action,executed='content' in result,
                                observation=result,observation_delivered=False))
            s.done = s.actions>=s.max_actions
            v.save(s.out/'trace.json',s.trace)
            return result
        obs = raw(action)
        if obs.get('status')=='EDITED':
            pending = None
        if action==dict(tool='test') and obs.get('status')=='FAIL':
            pending = None
            if obs['category'] not in ('transition_mismatch','insufficient_detection'):
                return obs
            require(obs['source_sha256']==v.sha(path),'Stale failure')
            if recorded is None:
                r = v.read(s.out/f'public-{s.actions:02d}'/'result.json')
                require(r['evaluation_role']=='public' and r['source_sha256']==v.sha(path)
                        and r['reward']==0 and r['category']==obs['category'],'Wrong role')
                pending = measure(slot,path.read_bytes().decode(),s.actions,r['observation'])
            else:
                pending = recorded.get(s.actions)
            if slot['feedback']!=READ:
                require(pending and pending['source_sha256']==v.sha(path)
                        and pending['test']==s.actions,'Wrong measurement')
                obs['scope'] = pending
                v.save(s.out/'trace.json',s.trace)
        return obs
    s.handle = use


def delivered(slot,trace):
    """Bind an instrument read to the test, not the action which fetched it."""
    pending = {}
    for e in trace:
        obs = e['observation']
        if 'scope' in obs:
            require(slot['arm'] in ('B','D') and slot['feedback']!='category'
                    and e['action']==dict(tool='test') and obs['status']=='FAIL'
                    and obs['scope']['test']==e['action_index'],'Unsolicited feedback')
            pending[e['action_index']] = obs['scope']
        if e['executed'] and e['action']==dict(tool='read',file='scope.json'):
            content = obs['content']
            require(slot['arm']=='C' and content['test']<e['action_index']
                    and pending.setdefault(content['test'],content)==content,'Different readout')
    return pending

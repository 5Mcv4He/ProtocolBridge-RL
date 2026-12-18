"""Public-only sampled VCD observations on shortest-sequence tasks."""
from functools import lru_cache
from itertools import permutations
from pathlib import Path
import json

from task_families.lin_sequence import catalog, session, model
from . import exchange
from .receiver import ROOT
from .exchange import require,v,fingerprint

CAUSE = 'sequence_failure_class_v1'
WAVE = 'sequence_wave_v1'


@lru_cache(maxsize=1)
def inventory():
    return {c.name:c for c in catalog.cases()}


def allocation():
    for i,(solutions,group) in enumerate(catalog.unique()):
        c = group[0]
        key = dict(task=c.name,kind=c.c.kind,variant=c.c.variant,origin=list(c.names),
                   spec=fingerprint(c.spec()),initial=fingerprint(c.start()),
                   verifier=v.api.digest(session.identity(c)))
        for j,arm in enumerate(list(permutations('ACW'))[i%6]):
            yield dict(key,trial=f'wave-{i:02d}-{j}',condition=v.api.digest(key),arm=arm,
                       feedback={'A':'category','C':CAUSE,'W':WAVE}[arm],
                       limits=vars(v.Limits(4,False)))


def projection(case,seq):
    states = model.initial(case.devices)[0]
    result = []
    for j,(node,outputs) in enumerate(model.trace(case.devices,seq)):
        a,b = (''.join(map(str,states[i]+outputs[i])) for i in (1,2))
        result.append(dict(cycle=j+1,cmd=seq[j],A=a,B=b))
        states = node[0]
    return result


def attach(s,slot):
    policy = slot['feedback']
    case = inventory()[slot['task']]
    require(policy in (CAUSE,WAVE) and s.actions==0 and s.filename=='events.json'
            and s.task['task_id']==case.name and not s.limits.status
            and (s.work/'spec.md').read_text()==case.spec(),'Wrong profile')
    original = s.handle

    def handle(action):
        obs = original(action)
        if action==dict(tool='test') and obs.get('status')=='FAIL':
            f = s.work/s.filename
            require(s.trace[-1]['observation'] is obs and v.sha(f)==obs['source_sha256']
                    and obs['category']=='insufficient_detection','Wrong test')
            seq = case.parse(f.read_bytes())
            cause = case.objective(seq)
            require(cause in ('collision','long'),'Unexpected result')
            visible = projection(case,seq)
            p = s.out/f'public-{s.actions:02d}'/'result.json'
            if p.exists():
                raw = v.read(p)
                require(raw['evaluation_role']=='public' and raw['source_sha256']==v.sha(f)
                        and raw['observation']['actual']==visible
                        and raw['observation']['cause']==cause,'Wave disagreement')
            obs['diagnosis'] = ('not_all_histories_distinct' if cause=='collision'
                                else 'all_distinct_but_not_shortest')
            if policy==WAVE:
                obs['samples'] = dict(before_edge_bits=list(model.STATE[case.c.kind])+case.c.outputs,
                                      faulty_devices=visible)
            v.save(s.out/'trace.json',s.trace)
        return obs
    s.handle = handle


def controls(prefix=None):
    for case in inventory().values():
        for label,text in session.probes(case):
            for role in ('public','terminal','heldout'):
                with session.sim.TemporaryDirectory() as tmp:
                    path = Path(tmp)/'events.json'
                    path.write_bytes(text.encode())
                    result = session.Grader(case,prefix).evaluate(path,role)
                    target = dict(invalid=None,positive=1,long=0,prefix=0)[label]
                    require(result['reward']==target,'Unqualified control')
                    if target is not None:
                        obs = result['observation']
                        require(obs.pop('actual')==projection(case,case.parse(text.encode())) and
                                obs['cause']==dict(positive='pass',long='long',prefix='collision')[label],
                                'Unexpected control observation')
                    yield dict(result,label=label)

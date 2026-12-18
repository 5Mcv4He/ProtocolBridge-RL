"""Reconcile public work, adaptive probes and complete contract checks."""
from collections import Counter
import json
from . import sideband as sb,exchange
from .exchange import require,v,fingerprint
from .receiver import ROOT


def controls(prefix=None,simulate=False):
    j = sb.verify
    stream = [json.loads(line) for line in (ROOT/'enable-controls.jsonl').read_text().splitlines()]
    if simulate:
        fresh = j.controls(prefix)
    checklist = {}
    for c in j.cat.family():
        bank = j.challenge(c)
        for k,bad in bank.items():
            text = j.cat.program(c,k)
            nodes = j.logic.parse(text.encode(),c.inputs,c.outputs)
            for role in j.rx.MODES:
                checklist[c.name,k,role] = (c,bad,text,nodes)
    seen = set()
    for item in stream:
        key = item['task_id'],item['control'],item['evaluation_role']
        require(key not in seen and key in checklist,'Wrong control')
        seen.add(key)
        c,bad,text,nodes = checklist[key]
        role = key[-1]
        monitor = j.cat.monitor(c,role)
        expected = j.predict(c,text.encode(),role)
        status = item['observation']
        good = not bad
        require(item['source_sha256']==fingerprint(text) and item['verifier']==v.api.digest(j.identity())
                and item['bench']==fingerprint(monitor[0]) and item['emitted']==fingerprint(
                    j.core.circuit(c,nodes)) and item['disagreements']==len(bad)
                and item['reward']==int(good) and item['verification_complete']==good
                and item['category']==('pass' if good else 'transition_mismatch')
                and item['checked']==(2048 if good else expected['index']+1)
                and status==dict(expected,compile_s=status['compile_s'],simulation_s=status['simulation_s'])
                and min(status['compile_s'],status['simulation_s'])>0,'Unverified control')
        if simulate:
            require(j.core.stable(item)==j.core.stable(next(fresh)),'Simulation drift')
    require(len(seen)==len(checklist)==144,'Missing controls')
    return dict(controls=len(seen),seconds=round(sum(r['observation']['compile_s']+
        r['observation']['simulation_s'] for r in stream),4))


def test_result(c,src,role,receipt):
    j = sb.verify
    require(receipt['evaluation_role']==role and receipt['source_sha256']==fingerprint(src),
            'Wrong role or revision')
    try:
        diff = j.predict(c,src.encode(),role)
    except j.logic.Invalid:
        require(receipt['reward'] is None and receipt['category']=='invalid_submission',
                'Unexplained rejection')
        return None
    ok = diff['status']=='pass'
    require(receipt['checked']==(2048 if ok else diff['index']+1)
            and receipt['verification_complete']==ok and receipt['reward']==int(ok),
            'Incomplete or false result')
    return ok


def observe(doc):
    row = exchange.replay(doc)
    j = sb.verify
    c = j.cat.Contract(row['kind'],row['variant'])
    src = j.cat.program(c,row['origin'])
    require(doc['initial']=={'spec.md':c.spec(),'policy.sv':src},'Starter mismatch')
    base = set(j.core.errors(c,src.encode()))
    attempted = invalid = seen = 0
    views = set()
    for e in doc['trace']:
        a,z = e['action'],e['observation']
        if not e['executed']:
            continue
        if a['tool']=='edit':
            src = a['content']
        elif a['tool']=='test':
            r = doc['public'][f"public-{e['action_index']:02d}"]
            verdict = test_result(c,src,'public',r)
            invalid += verdict is None
            seen += int('edge' in z and e['observation_delivered'])
        elif a['tool']=='read' and a['file'].startswith('probe:'):
            attempted += 1
            point = z['content']
            require(row['feedback']==sb.PROBE and point['source_sha256']==fingerprint(src) and
                    set(point)=={'inputs','observed','source_sha256'},'Unbound probe')
            if e['observation_delivered']:
                views.add((fingerprint(src),tuple(point['inputs'][k] for k in c.inputs)))
    require(attempted<=4,'Probe cap exceeded')
    introduced = remaining = None
    if row['submitted'] and test_result(c,src,'terminal',doc['terminal']) is not None:
        bad = set(j.core.errors(c,src.encode()))
        introduced = len(bad-base)
        remaining = len(bad&base)
    return dict(row,success=int(row['reward']==1),binary=int(row['reward'] is not None),
                queries=attempted,distinct_points=len(views),edges=seen,invalid_tests=invalid,
                introduced=int(bool(introduced)),new_errors=introduced,remaining=remaining)


def audit(path):
    slots = list(sb.allocation())
    require({p.stem for p in path.glob('*.json')}=={s['trial'] for s in slots},'Incomplete experiment')
    seen = set()
    for slot in slots:
        d = v.read(path/(slot['trial']+'.json'))
        require(d['slot']==slot,'Different condition')
        for r in d['calls']:
            key = r['response']['id']
            require(key not in seen,'Repeated response')
            seen.add(key)
        yield observe(d)


def compare(rows):
    result = {}
    groups = {}
    for arm in 'AEP':
        g = [r for r in rows if r['arm']==arm]
        groups[arm] = {r['condition']:r for r in g}
        require(len(groups[arm])==len(g)==18,'Unbalanced treatment')
        result[arm] = {k:round(sum(r[k] for r in g),4) for k in (
            'starts','success','binary','requests','tokens','cache_tokens','tests','invalid_tests',
            'queries','distinct_points','edges','seconds','grade_seconds','repair_opportunity_chain',
            'submitted','submitted_untested','introduced')}
        result[arm]['by_kind'] = Counter(r['kind'] for r in g if r['success'])
        result[arm]['by_fault'] = Counter(r['origin'] for r in g if r['success'])
        result[arm]['users'] = sum(bool(r['queries']) for r in g)
    for x,y in ('AE','EP','AP'):
        result[x+y] = Counter(groups[y][k]['success']-r['success'] for k,r in groups[x].items())
    return result


if __name__=='__main__':
    print(controls())
    folder = ROOT/'join-study'
    if folder.exists():
        print(json.dumps(compare(list(audit(folder))),indent=2))

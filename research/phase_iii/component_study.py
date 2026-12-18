"""Separate acquisition of a sampled bit from application of a service rule."""
from collections import Counter
from functools import lru_cache
import json
import re

from . import admission_component as comp, exchange
from .exchange import require,v,fingerprint
from .receiver import ROOT


@lru_cache(maxsize=6)
def surfaces(c):
    return {k:set(comp.core.errors(c,comp.cat.program(c,k).encode())) for k in comp.FAULTS}


def partitions(c):
    sides = surfaces(c)
    a,b,z = (sides[k] for k in comp.FAULTS)
    return dict(sample_only=(a-b)&z,policy_only=(b-a)&z,shared=a&b&z,
                interaction=z-(a|b),masked=(a|b)-z)


def controls(records):
    index = {(r['trial'],r['tag']):r for r in records}
    expected = [s for s in comp.allocation() if s['block']==0]
    require(len(index)==len(records)==4*len(expected)==216,'Missing control')
    for s in expected:
        c = comp.cat.Contract(s['kind'],s['variant'])
        for tag in ('first','wrong','fixed','terminal'):
            r = index[s['trial'],tag]
            good = tag in ('fixed','terminal')
            role = 'public' if tag in ('first','fixed') else 'terminal'
            src = comp.reference(c,s['arm']) if good else comp.cat.program(c,s['origin'])
            terms = comp.parse(c,src.encode(),s['arm'])
            bad = comp.errors(c,terms)
            obs = comp.prediction(bad,role)
            measured = r['result']
            dut = comp.core.circuit(c,terms)
            if s['arm']=='H':
                dut = dut.replace(';\n',';\n'+comp.MODULE,1)
            require(r['condition']==s['condition'] and r['role']==role
                    and r['reward']==int(good) and bool(bad)!=good
                    and r['checked']==(2048 if good else obs['index']+1)
                    and r['source']==fingerprint(src) and r['emitted']==fingerprint(dut)
                    and r['bench']==fingerprint(comp.cat.monitor(c,role)[0])
                    and min(measured['compile_s'],measured['simulation_s'])>0
                    and obs=={k:x for k,x in measured.items() if k not in ('compile_s','simulation_s')},
                    'Unconfirmed component control')
            if not good:
                require(set(bad)==surfaces(c)[s['origin']],'Changed functional start')
    return dict(controls=len(records),seconds=round(sum(
        r['result']['compile_s']+r['result']['simulation_s'] for r in records),4))


def check(c,src,arm,role,grade):
    require(grade['source_sha256']==fingerprint(src) and grade['evaluation_role']==role,
            'Different evaluated program')
    try:
        nodes = comp.parse(c,src.encode(),arm)
    except comp.logic.Invalid:
        require(grade['reward'] is None and grade['verification_complete'] is False
                and grade['category']=='invalid_submission','Invalid accepted')
        return None
    bad = comp.errors(c,nodes)
    obs = comp.prediction(bad,role)
    require(grade['reward']==int(not bad) and grade['verification_complete']==(not bad)
            and grade['category']==('transition_mismatch' if bad else 'pass')
            and grade['checked']==(obs['index']+1 if bad else 2048),'Incomplete activity')
    return set(bad)


def observe(d):
    r = exchange.replay(d)
    c = comp.cat.Contract(r['kind'],r['variant'])
    src = comp.cat.program(c,r['origin'])
    require(d['initial']=={'policy.sv':src,'spec.md':comp.spec(c,r['arm'])},
            'Unexpected public material')
    before = surfaces(c)[r['origin']]
    invalid = 0
    for e in d['trace']:
        if not e['executed']:
            continue
        a = e['action']
        if a['tool']=='edit':
            src = a['content']
        elif a['tool']=='test':
            value = check(c,src,r['arm'],'public',d['public'][f"public-{e['action_index']:02d}"])
            invalid += value is None
    final = check(c,src,r['arm'],'terminal',d['terminal']) if r['submitted'] else None
    return dict(r,success=int(r['reward']==1),valid=final is not None,invalid_tests=invalid,
                used_helper=bool(r['arm']=='H' and final is not None and re.search(r'\barrived\b',src)),
                collateral=None if final is None else len(final-before),
                residual=None if final is None else len(final&before),
                isolated={k:dict(n=len(pts),wrong=len(final&pts)) for k,pts in partitions(c).items()}
                if r['origin']=='both' and final is not None else {})


def audit(path):
    slots = list(comp.allocation())
    require({s['trial'] for s in slots}=={p.stem for p in path.glob('*.json')},'Different cohort')
    seen = set()
    for s in slots:
        d = v.read(path/(s['trial']+'.json'))
        require(s==d['slot'],'Different treatment')
        for call in d['calls']:
            key = call['response']['id']
            require(key not in seen,'Repeated request')
            seen.add(key)
        yield observe(d)


def compare(rows):
    groups = {}
    report = {}
    for arm in 'ATH':
        g = [r for r in rows if r['arm']==arm]
        groups[arm] = {(r['matching'],r['block']):r for r in g}
        require(len(g)==len(groups[arm])==36,'Missing block')
        report[arm] = {k:round(sum(r[k] for r in g),3) for k in (
            'starts','submitted','valid','success','tests','requests','tokens','invalid_tests',
            'used_helper','repair_opportunity_chain','seconds','grade_seconds')}
        report[arm].update(by_fault=Counter(r['origin'] for r in g if r['success']),
            by_block=Counter(r['block'] for r in g if r['success']),
            introduced=sum(bool(r['collateral']) for r in g),
            combined_valid=sum(bool(r['isolated']) for r in g),
            isolated={k:Counter('some_wrong' if r['isolated'][k]['wrong'] else 'all_correct'
                        for r in g if r['isolated'] and r['isolated'][k]['n'])
                      for k in ('sample_only','policy_only')})
    for x,y in ('AT','TH','AH'):
        delta = Counter()
        by_task = Counter()
        for key,a in groups[x].items():
            b = groups[y][key]
            require(a['initial']==b['initial'] and a['limits']==b['limits'],'Altered treatment')
            d = b['success']-a['success']
            delta[d] += 1
            by_task[a['task']] += d
        report[x+y] = dict(pairs=delta,leave_one_out=[sum(by_task.values())-k
                                                         for k in by_task.values()])
    return report


if __name__=='__main__':
    print(controls([json.loads(s) for s in (ROOT/'component-controls.jsonl').read_text().splitlines()]))
    print({c.name:{k:len(vs) for k,vs in partitions(c).items()} for c in comp.cat.family()})
    if (ROOT/'component-study').exists():
        print(json.dumps(compare(list(audit(ROOT/'component-study'))),indent=2))

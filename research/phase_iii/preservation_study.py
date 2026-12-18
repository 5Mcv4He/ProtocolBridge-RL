"""Recheck derived repairs and distinguish unchanged, fixed and newly broken inputs."""
from collections import Counter
import json
from . import preservation_policy as policy, assignment_guard as guard
from .preservation import study, pair, allocation, bank, POLICIES, point
from .exchange import require,v,fingerprint,replay

ROOT = policy.tasks.prior.ROOT


def evaluate(c,encoding,text,role):
    if encoding=="S" and not guard.allowed(text.encode()):
        return None,None
    bad = study.wrong(c,encoding,text)
    if bad is None:
        return None,None
    n = 2**len(c.pins)
    if not bad:
        return bad,n
    return bad,int(min(bad),2)+1 if role=='public' else n-int(max(bad),2)


def controls(records):
    index = {(r['trial'],r['tag']):r for r in records}
    slots = list(allocation())
    require(len(index)==len(records)==4*len(slots),'Wrong SDK inventory')
    for s in slots:
        c = pair.cells.generate.Cell(s['kind'])
        _,_,initial = bank()[s['parent']]
        raw = dict(pair.cells.controls.examples(c))['reference']
        check = pair.sv.convert(c,raw) if s['encoding']=='S' else pair.named.encode(c,raw).decode()
        for tag in ('wrong','first','fixed','terminal'):
            r = index[s['trial'],tag]
            role = 'public' if tag in ('first','fixed') else 'terminal'
            legal = tag in ('fixed','terminal')
            text = check if legal else initial
            bad,n = evaluate(c,s['encoding'],text,role)
            obs = r['result']
            bench = pair.cells.verify.material(c,role)[0]
            require(r['role']==role and r['condition']==s['condition']
                    and r['source']==fingerprint(text) and r['checked']==n
                    and r['bench']==fingerprint(bench)
                    and min(obs['compile_s'],obs['simulation_s'])>0
                    and bad is not None and bool(bad)!=legal
                    and r['reward']==int(legal),'Unverified control')
            if legal:
                require(obs['status']=='pass' and obs['observations']==n,'Incomplete run')
            else:
                word = min(bad) if role=='public' else max(bad)
                actual = point(c,s['encoding'],text,word)
                require(obs['status']=='counterexample' and obs['index']==n-1
                        and obs['check']=='decision' and str(actual)==obs['actual']
                        and obs['expected']==str(1-actual),'Nonfunctional rejection')
    return dict(runs=len(records),seconds=round(sum(r['result']['compile_s']+
                    r['result']['simulation_s'] for r in records),4))


def observe(data):
    row = replay(data)
    item,spec,start = bank()[row['parent']]
    name = 'decision.sv' if row['encoding']=='S' else 'decision.json'
    c = pair.cells.generate.Cell(item['kind'])
    require(data['initial']=={'spec.md':spec,name:start},'Not parent file')
    raw = start
    before = study.wrong(c,row['encoding'],start)
    exposed = changed = invalid = introduced_at_test = 0
    for e in data['trace']:
        if not e['executed']:
            continue
        a,z = e['action'],e['observation']
        if a['tool']=='edit':
            raw = a['content']
        if a['tool']!='test':
            continue
        rec = data['public'][f"public-{e['action_index']:02d}"]
        bad,n = evaluate(c,row['encoding'],raw,'public')
        require(z['status']==('INVALID' if bad is None else 'FAIL' if bad else 'PASS')
                and rec.get('checked')==n,'Invalid traversal')
        invalid += int(bad is None)
        if bad and bad-before:
            introduced_at_test += 1
        if bad and row['arm']!='A':
            word = min(bad)
            out = point(c,row['encoding'],raw,word)
            obs = dict(pins=dict(zip(c.pins,map(int,word),strict=True)),observed=out)
            if row['arm']=='D':
                obs['starting_file_output'] = point(c,row['encoding'],start,word)
            require(z['counterexample']==obs,'Observed the wrong input')
            exposed += int(e['observation_delivered'])
            changed += int(e['observation_delivered'] and word not in before)
        else:
            require('counterexample' not in z,'Unexpected disclosure')
    final,n = evaluate(c,row['encoding'],raw,'terminal') if row['submitted'] else (None,None)
    require(data['terminal'].get('checked')==n and
            row['reward']==(None if final is None else int(not final)),'Terminal mismatch')
    output = sum(d['response']['usage']['completion_tokens'] for d in data['calls'])
    micro = (row['tokens']-output-row['cache_tokens'])*2 + output*8 + row['cache_tokens']*.04
    return dict(row,invalid_tests=invalid,exposed=exposed,changed_shown=changed,
                observed_regression=int(introduced_at_test>0),
                introduced_now=None if final is None else len(final-before),
                old_left=None if final is None else len(final&before),fee_micro_cny=micro,
                old_eliminated=final is not None and not (final&before),
                success=int(row['reward']==1),valid=final is not None)


def audit(root):
    slots = list(allocation())
    require({r['trial'] for r in slots}=={f.stem for f in root.glob('*.json')},'Incomplete study')
    seen = set()
    for slot in slots:
        data = v.read(root/(slot['trial']+'.json'))
        require(data['slot']==slot,'Plan mismatch')
        for call in data['calls']:
            key = call['response']['id']
            require(key not in seen,'Duplicate receipt')
            seen.add(key)
        yield observe(data)


def compare(rows):
    groups = {}
    result = {}
    for arm in POLICIES:
        g = [r for r in rows if r['arm']==arm]
        groups[arm] = {r['parent']:r for r in g}
        require(len(g)==len(groups[arm])==len(bank()),'Missing start')
        result[arm] = {k:round(sum(r[k] for r in g),3) for k in (
            'starts','success','valid','exposed','changed_shown','tokens','requests','tests',
            'invalid_tests','repair_opportunity_chain','submitted','seconds','grade_seconds',
            'observed_regression','old_eliminated','fee_micro_cny')}
        result[arm].update(affected=sum(r['exposed']>0 for r in g),
            changed_affected=sum(r['changed_shown']>0 for r in g),
            collateral=sum(bool(r['introduced_now']) for r in g),
            by_object=Counter(r['kind'] for r in g if r['success']),
            by_type=Counter(r['origin'] for r in g if r['success']),
            by_syntax=Counter(r['encoding'] for r in g if r['success']))
    for x,y in ('AP','PD','AD'):
        result[x+y] = Counter(groups[y][k]['success']-r['success'] for k,r in groups[x].items())
    return result


if __name__=='__main__':
    proof = [json.loads(s) for s in (ROOT/'keep-controls.jsonl').read_text().splitlines()]
    print(controls(proof))
    if (ROOT/'keep-study').is_dir():
        data = list(audit(ROOT/'keep-study'))
        print(json.dumps(dict(comparison=compare(data),strategies=policy.measure(data)),indent=2))

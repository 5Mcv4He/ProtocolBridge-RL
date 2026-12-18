"""Audit separate and interacting fault witnesses. No hidden score access."""
from collections import Counter
import json
from . import masking as m,exchange
from .receiver import ROOT
from .exchange import v,require,fingerprint


def check_controls(census,records):
    tasks = list(m.case.cat.family())
    require(len(tasks)==len(census)==6,'Incomplete census')
    for c,row in zip(tasks,census,strict=True):
        n = {k:len(g) for k,g in m.case.classes(c).items()}
        observed = row['observed']
        require(row['counts']==n and row['object']==c.name and
                observed['status']=='pass' and observed['observations']==sum(n.values())==1024
                and row['verifier']==v.api.digest(m.verify.identity())
                and row['dut']==fingerprint(m.verify.bank(c)),'Bad census')
    index = {(z['trial'],z['tag']):z for z in records}
    require(len(index)==len(records)==180,'Duplicate or missing controls')
    for slot in m.allocation():
        if slot['block']:
            continue
        t = m.inventory()[slot['task']]
        bank = m.case.classes(t.c)
        other = next(k for k in bank if k not in ('000',t.goal))
        for tag,key in [('initial','000'),('unrelated',other),('wrong',other),
                        ('fixed',t.goal),('terminal',t.goal)]:
            record = index[slot['trial'],tag]
            role = 'terminal' if tag in ('wrong','terminal') else 'public'
            bits = bank[key][-1 if key==t.goal else 0]
            obs = record['result']
            require(record['condition']==slot['condition'] and record['flags']==key and
                    record['role']==role and record['reward']==int(key==t.goal) and
                    record['source']==fingerprint(t.encode(bits)) and
                    record['bench']==fingerprint(m.verify.material(t.c,bits,role)[0])
                    and record['checked']==obs['observations']==1 and obs['status']=='pass',
                    'Invalid control')
    times = [r['result'] for r in records]+[z['observed'] for z in census]
    return dict(objects=len(tasks),active_inputs=1024*len(tasks),controls=len(records),
                seconds=round(sum(t['compile_s']+t['simulation_s'] for t in times),4))


def grade(t,src,role,r):
    bits = t.parse(src.encode())
    require(r['source_sha256']==fingerprint(src) and r['evaluation_role']==role,
            'Wrong input or role')
    if bits is None:
        require(r['reward'] is None and r['category']=='invalid_submission'
                and not r['verification_complete'],'Unexpected grade')
        return None
    outputs = m.case.outcome(t.c,bits)
    flags = m.case.signature(outputs)
    ok = flags==t.goal
    require(r['checked']==1 and r['verification_complete'] and r['reward']==int(ok)
            and r['category']==('pass' if ok else 'insufficient_detection')
            and r['evidence_sha256']==v.api.digest([t.name,bits,outputs]),'False result')
    return flags


def observe(data):
    row = exchange.replay(data)
    t = m.inventory()[row['task']]
    text = m.INITIAL
    require(data['initial']=={'witness.json':text,'spec.md':t.spec()},'Wrong start')
    tested = []
    shown = changed = 0
    for step in data['trace']:
        if not step['executed']:
            continue
        a,z = step['action'],step['observation']
        if a['tool']=='edit':
            text = a['content']
        if a['tool']=='test':
            r = data['public'][f"public-{step['action_index']:02d}"]
            sig = grade(t,text,'public',r)
            if 'observed_mismatch_TPB' in z:
                require(row['arm']=='F' and z['observed_mismatch_TPB']==sig and
                        sig not in (None,t.goal),'Unsubstantiated feedback')
                shown += int(step['observation_delivered'])
            if tested and None not in (sig,tested[-1]):
                changed += int(sig!=tested[-1])
            tested.append(sig)
    final = grade(t,text,'terminal',data['terminal']) if row['submitted'] else None
    target = {'101':'timing','011':'policy','001':'joint','100':'mask'}[t.goal]
    return dict(row,objective=target,success=int(final==t.goal),
                exposed=bool(shown),invalid=tested.count(None),changed=changed,
                initial_pass=bool(tested and tested[0]==t.goal),
                unique=len(set(tested)-{None}),terminal_flags=final)


def audit(folder):
    slots = list(m.allocation())
    require(len(slots)==72 and {r['trial'] for r in slots}=={p.stem for p in folder.glob('*.json')},
            'Incomplete allocation')
    ids = set()
    for s in slots:
        d = v.read(folder/(s['trial']+'.json'))
        require(d['slot']==s,'Slot drift')
        for call in d['calls']:
            key = call['response']['id']
            require(key not in ids,'Repeated response')
            ids.add(key)
        yield observe(d)


def compare(rows):
    result = {}
    pairs = {}
    for arm in 'AF':
        g = [r for r in rows if r['arm']==arm]
        pairs[arm] = {(r['task'],r['block']):r for r in g}
        require(len(g)==len(pairs[arm])==36,'Missing pair')
        result[arm] = {k:round(sum(r[k] for r in g),3) for k in (
            'starts','success','submitted','tests','initial_pass','invalid','exposed','changed',
            'unique','repair_opportunity_chain','requests','tokens','cache_tokens','seconds',
            'grade_seconds','submitted_untested')}
        result[arm]['solved'] = Counter(r['objective'] for r in g if r['success'])
        result[arm]['wrong'] = Counter(r['terminal_flags'] for r in g if r['reward']==0)
    wins,services = Counter(),Counter()
    for k,r in pairs['A'].items():
        delta = pairs['F'][k]['success']-r['success']
        wins[delta] += 1
        services[r['kind']] += delta
    result['paired'] = wins
    result['without'] = {k:sum(services.values())-v for k,v in services.items()}
    return result


if __name__=='__main__':
    print(check_controls(*([json.loads(s) for s in (ROOT/f'mask-{name}.jsonl').read_text().splitlines()]
                           for name in ('census','controls'))))
    if (ROOT/'mask-study').exists():
        print(json.dumps(compare(list(audit(ROOT/'mask-study'))),indent=2))

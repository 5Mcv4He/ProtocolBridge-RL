"""Audit legal order, local optimality, public pair feedback, and matched contrasts."""
from collections import Counter
from itertools import combinations
import json
from . import exchange, shrink as s
from .exchange import require,v,fingerprint
from .receiver import ROOT


def summary(t):
    """Recalculate the finite certificate from command histories only."""
    raw = []
    lengths = []
    cycles = 0
    for n in range(1,len(t.commands)+1):
        for idx in combinations(range(1,len(t.commands)+1),n):
            seq = t.sequence(idx)
            dump,k = s.red.wave_review.evidence(t.case,seq)
            bench = s.verify.session.sim.top(t.case,seq,'terminal')[0]
            require((k==3)==all(t.domain[idx]),'Inconsistent history')
            if k==3:
                lengths.append(n)
            cycles += n
            raw.append([idx,dump,k,fingerprint(bench)])
    require(min(lengths)==t.minimum,'Wrong minimum')
    return dict(task=t.name,parent=fingerprint(t.raw),verifier=v.api.digest(s.verify.identity(t)),
                schedules=len(raw),cycles=cycles,separating=len(lengths),minimum=min(lengths),
                optimal=lengths.count(t.minimum),digest=v.api.digest(raw))


def controls(census,records):
    tasks = s.inventory()
    require(len(census)==len(tasks)==20,'Incomplete trace census')
    for t,z in zip(tasks.values(),census,strict=True):
        require(summary(t).items()<=z.items() and z['seconds']>0,'Wrong certificate')
    index = {(r['trial'],r['tag']):r for r in records}
    require(len(index)==len(records)==400,'Bad control inventory')
    for slot in s.allocation():
        if slot['block']:
            continue
        t = tasks[slot['task']]
        pos = next(k for k in t.domain if t.result(k)=='pass')
        for tag,text in [('initial',t.start()),('collision','[1]'),('wrong','[1]'),
                         ('fixed',json.dumps(pos)),('terminal',json.dumps(pos))]:
            r = index[slot['trial'],tag]
            idx = t.parse(text.encode())
            role = 'terminal' if tag in ('wrong','terminal') else 'public'
            seq = t.sequence(idx)
            h,k = s.red.wave_review.evidence(t.case,seq)
            bench = s.verify.session.sim.top(t.case,seq,role)[0]
            require(r['role']==role and r['condition']==slot['condition'] and
                    r['source']==fingerprint(text) and r['bench']==fingerprint(bench) and
                    r['dump']==h and r['cause']==t.result(idx) and r['checked']==len(seq)
                    and r['unrestricted']==t.case.objective(seq) and
                    r['reward']==int(tag in ('fixed','terminal'))==int(t.result(idx)=='pass')
                    and r['seconds']>0,'Bad control')
    return dict(controls=len(records),different=sum(not z['reducible'] for z in s.red.seeds().values()),
                **{k:round(sum(z[k] for z in census),4) for k in
                   ('cycles','schedules','seconds','optimal','separating')})


def check(t,text,role,r):
    require(r['source_sha256']==fingerprint(text) and r['evaluation_role']==role,'Unbound input')
    idx = t.parse(text.encode())
    if idx is None:
        require(r['category']=='invalid_submission' and r['reward'] is None
                and not r['verification_complete'],'Accepted invalid indices')
        return 'invalid'
    h,k = s.red.wave_review.evidence(t.case,t.sequence(idx))
    cause = t.result(idx)
    require(r['evidence_sha256']==h and r['checked']==len(idx) and r['verification_complete']
            and r['category']==('pass' if cause=='pass' else 'insufficient_detection')
            and (k==3)==(cause!='collision') and r['reward']==int(cause=='pass'),'Wrong trace grade')
    return cause


def observe(doc):
    row = exchange.replay(doc)
    t = s.inventory()[row['task']]
    src = t.start()
    require(doc['initial']=={'spec.md':t.spec(row['arm'] in 'BD'),'keep.json':src},
            'Wrong starting file')
    tested = []
    seen = 0
    for e in doc['trace']:
        if not e['executed']:
            continue
        action,z = e['action'],e['observation']
        if action['tool']=='edit':
            src = action['content']
        elif action['tool']=='test':
            kind = check(t,src,'public',doc['public'][f"public-{e['action_index']:02d}"])
            tested.append(kind)
            info = z.get('first_output_difference_in_reduced_cycles')
            if row['feedback']==s.FIRST and kind in ('long','collision'):
                pairs = t.domain[t.parse(src.encode())]
                require(info==dict(zip(('correct_vs_A','correct_vs_B','A_vs_B'),pairs,strict=True)),
                        'Wrong cycle')
                seen += int(e['observation_delivered'])
            else:
                require(info is None,'Unexpected pair disclosure')
    outcome = check(t,src,'terminal',doc['terminal']) if row['submitted'] else 'missing'
    return dict(row,success=int(outcome=='pass'),outcome=outcome,
                separates=outcome in ('long','pass'),exposed=seen>0,
                unrestricted=bool(s.red.seeds()[t.case.name]['reducible']),
                invalid= tested.count('invalid'),initial_pass=bool(tested and tested[0]=='pass'))


def audit(folder):
    slots = list(s.allocation())
    require(len(slots)==160 and {z['trial'] for z in slots}=={p.stem for p in folder.glob('*.json')},
            'Incomplete shrink study')
    ids = set()
    for slot in slots:
        d = v.read(folder/(slot['trial']+'.json'))
        require(d['slot']==slot,'Condition drift')
        for c in d['calls']:
            key = c['response']['id']
            require(key not in ids,'Repeated response')
            ids.add(key)
        yield observe(d)


def compare(rows):
    report = {}
    pairs = {}
    for arm in 'ABCD':
        g = [r for r in rows if r['arm']==arm]
        pairs[arm] = {(r['task'],r['block']):r for r in g}
        require(len(g)==len(pairs[arm])==40,'Incomplete cell')
        report[arm] = {k:round(sum(r[k] for r in g),3) for k in (
            'starts','success','submitted','tests','initial_pass','invalid','exposed',
            'separates','repair_opportunity_chain','requests','tokens','cache_tokens','seconds',
            'grade_seconds','submitted_untested')}
        report[arm].update(outcomes=Counter(r['outcome'] for r in g),
            by_block=[sum(z['success'] for z in g if z['block']==b) for b in (0,1)],
            gap=sum(r['success'] for r in g if not r['unrestricted']))
    for term,weights in [('length',(-1,1,-1,1)),('pairs',(-1,-1,1,1)),('interaction',(1,-1,-1,1))]:
        values = {}
        for key,r in pairs['A'].items():
            scale = 1 if term=='interaction' else 2
            values[key] = (r['kind'],sum(w*pairs[arm][key]['success'] for arm,w in
                                      zip('ABCD',weights,strict=True))/scale)
        def mean(remove):
            g = [v for obj,v in values.values() if obj!=remove]
            return round(sum(g)/len(g),4)
        report[term] = dict(delta=mean(None),without={obj:mean(obj) for obj in
                            ('mailbox','reply','notify')})
    return report


if __name__=='__main__':
    print(controls(*([json.loads(s) for s in (ROOT/f'shrink-{name}.jsonl').read_text().splitlines()]
                     for name in ('census','controls'))))
    if (ROOT/'shrink-study').exists():
        print(json.dumps(compare(list(audit(ROOT/'shrink-study'))),indent=2))

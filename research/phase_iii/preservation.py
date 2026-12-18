"""Re-seed repair with distinct observed regressions. No held-out information."""
from functools import lru_cache
from itertools import permutations
from . import assignment_guard as guard, decision_review as prior
from .exchange import require, fingerprint,v

study = prior.study
pair = study.pair
POINT = 'public_decision_pin_v1'
DELTA = 'public_decision_delta_v1'
POLICIES = {'A':'category','P':POINT,'D':DELTA}


@lru_cache(maxsize=1)
def bank():
    folder = prior.ROOT/'logic-study'
    rows = list(study.audit(folder))
    items = {}
    for row in rows:
        if row['reward']!=0 or not row['introduced']:
            continue
        d = v.read(folder/(row['trial']+'.json'))
        cell = pair.cells.generate.Cell(row['kind'])
        text = d['submission']
        old = study.wrong(cell,row['arm'],d['initial'][d['task']['deliverable']])
        new = study.wrong(cell,row['arm'],text)
        require(new-old and len(new-old)==row['introduced'],'Missing regression')
        spec = d['initial']['spec.md']
        if row['arm']=='S':
            spec += '\nXNOR tokens ^~ and ~^ are outside this profile. Separate XOR and complement with a space.\n'
        item = dict(lexical=guard.identity() if row['arm']=='S' else None,parent=row['trial'],task=cell.name,kind=cell.kind,encoding=row['arm'],
                    origin='mixed' if new&old else 'exchanged',
                    spec=fingerprint(spec),initial=fingerprint(text),verifier=row['verifier'],
                    adapter=row.get('adapter'),before=len(old),errors=len(new),
                    introduced=len(new-old),example=min(new-old))
        items.setdefault((cell.name,tuple(sorted(new))),(item,spec,text))
    return {item['parent']:(item,spec,text) for item,spec,text in items.values()}


def allocation():
    for j,(item,_,_) in enumerate(bank().values()):
        order = list(permutations(POLICIES))[j%6]
        for k,arm in enumerate(order):
            yield dict(item,condition=v.api.digest(item),trial=f'keep-{j:02d}-{k}',arm=arm,
                       limits=vars(v.Limits(4,False)),feedback=POLICIES[arm])


def materialize(slot,root,prefix=None):
    item,spec,text = bank()[slot['parent']]
    require(item.items()<=slot.items() and v.api.digest(item)==slot['condition'],'Bad provenance')
    cell = pair.cells.generate.Cell(item['kind'])
    sv = item['encoding']=='S'
    grader = pair.sv.Grader if sv else pair.named.Grader
    name = 'decision.sv' if sv else 'decision.json'
    require((spec.startswith(pair.sv.spec(cell)) if sv else spec==pair.named.spec(cell)) and
            item['initial']==fingerprint(text) and item['spec']==fingerprint(spec),'Seed drift')
    dest = root/slot['condition']
    dest.mkdir(parents=True,exist_ok=True)
    files = {}
    for key,src in [('spec.md',spec),(name,text)]:
        path = dest/key
        if not path.exists():
            path.write_bytes(src.encode())
        require(path.read_bytes()==src.encode(),'File drift')
        files[key] = path
    return guard.protect(dict(task_id=cell.name,deliverable=name),files,grader(cell,prefix),grader.replay)


def point(cell,encoding,text,word):
    if encoding=='S':
        node = pair.sv.tree(cell,text.encode())
        require(node is not None,'Invalid assignment')
        return int(pair.sv.logic.evaluate(node,dict(zip(cell.pins,map(int,word),strict=True))))
    terms = pair.cells.verify.parse(cell,pair.named.translate(cell,text.encode()))
    return int(any(all(x=='-' or x==y for x,y in zip(t,word,strict=True)) for t in terms))


def attach(s,slot):
    policy = slot['feedback']
    c = pair.cells.generate.Cell(slot['kind'])
    enc = slot['encoding']
    f = s.work/s.filename
    seed = f.read_bytes().decode()
    require(s.task['task_id']==c.name and fingerprint(seed)==slot['initial'] and s.actions==0
            and policy in (POINT,DELTA),'Not a matched repair')
    base = s.handle

    def handle(action):
        z = base(action)
        if z.get('status')=='FAIL':
            require(action=={'tool':'test'} and s.trace[-1]['observation'] is z and
                    z['category']=='transition_mismatch' and z['source_sha256']==v.sha(f),
                    'Untrusted feedback')
            src = f.read_bytes().decode()
            word = min(study.wrong(c,enc,src))
            output = point(c,enc,src,word)
            live = s.out/f'public-{s.actions:02d}'/'result.json'
            if live.exists():
                grade = v.read(live)
                r = grade['observation']
                require(grade['evaluation_role']=='public' and grade['source_sha256']==v.sha(f)
                        and r['index']==int(word,2) and r['actual']==str(output),
                        'Incorrect public observation')
            evidence = dict(pins=dict(zip(c.pins,map(int,word),strict=True)),observed=output)
            if policy==DELTA:
                evidence['starting_file_output'] = point(c,enc,seed,word)
            z['counterexample'] = evidence
            v.save(s.out/'trace.json',s.trace)
        return z
    s.handle = handle


if __name__=='__main__':
    from collections import Counter
    print(Counter((k['kind'],k['origin']) for k,_,_ in bank().values()))
    print(len(bank()),len(list(allocation())))

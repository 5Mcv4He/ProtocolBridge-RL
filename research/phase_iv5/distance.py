"""A one-bit change in a full-coverage pattern set can prevent deletion-only compaction."""
from dataclasses import asdict
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from . import trim
from .matched import fingerprint,require,v



def pairs(m,n):
    """Find an irreducible cover and a one-bit neighbor with exactly one deletion."""

    sites = sorted(set.union(set(),*m.values()))
    masks = {v:sum(1<<sites.index(x) for x in e) for v,e in m.items()}
    full = (1<<len(sites))-1
    def covers(xs):
        result = 0
        for x in xs:
            result |= masks[x]
        return result==full
    for hard in combinations(sorted(m),n+1):
        if not covers(hard) or any(covers(xs) for xs in combinations(hard,n)):
            continue
        for i,old in enumerate(hard):
            for bit,char in enumerate(old):
                flip = old[:bit]+str(1-int(char))+old[bit+1:]
                if flip in hard:
                    continue
                easy = hard[:i]+(flip,)+hard[i+1:]
                optimal = [xs for xs in combinations(easy,n) if covers(xs)]
                if len(optimal)==1:
                    yield easy,hard,optimal[0]


GATE = trim.consumer.ROOT/'distance-controls.json'


@lru_cache(None)
def screens():
    panels = {}
    rng = Random(4570)
    for key,p in sorted(trim.faults.a.inventory().items()):
        _,m,n = trim.preservation.oracle(key)
        found = {}
        seen = set()
        for a,b,solution in pairs(m,n):
            canonical = {frozenset(a),frozenset(b)}
            if seen & canonical:
                continue
            seen.update(canonical)
            order = rng.sample(range(n+1),n+1)
            def render(rows):
                return json.dumps([rows[i] for i in order])
            found[key+'-'+str(len(found))] = (render(a),render(b),list(solution))
            if len(found)==2:
                break
        panels[key] = found
    return panels


def inputs():
    for name,group in screens().items():
        p = trim.faults.a.inventory()[name]
        for pair,(easy,hard,answer) in group.items():
            for label,text in [('delete_possible',easy),('replacement_needed',hard)]:
                entry = dict(task=name,pair=pair,distance=label,initial=fingerprint(text),
                             origin='rewrite',kind='pin_atpg',parent_trial=None,
                             verifier=v.api.digest(trim.identity()),spec=fingerprint(trim.spec(p,'rewrite')))
                yield entry,p,text,answer


def cases(words,answer):
    yield 'valid',json.dumps(answer),1
    yield 'reverse',json.dumps(answer[::-1]),1
    yield 'too_long',json.dumps(words),0
    yield 'bad_type','{}',None
    for i in range(len(words)):
        seq = words[:i]+words[i+1:]
        yield 'delete_'+str(i),json.dumps(seq),int(set(seq)==set(answer))


def controls(prefix=None):
    for entry,p,text,answer in inputs():
        g = trim.Grader(p,'rewrite',text,prefix)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'patterns.json'
            for k,item,y in cases(json.loads(text),answer):
                path.write_text(item)
                for role in ('public','terminal','heldout'):
                    result = g.grade(path,path.parent/(k+'-'+role),role)
                    require(result['reward']==y and result['verification_complete']==(y is not None)
                            and result['verifier']==entry['verifier'],'Wrong deletion witness')
                    if k=='too_long':
                        require(result['detected']==result['total']!=0,'Missing detection before repair')
                    yield dict(pair=entry['pair'],start=entry['initial'],case=k,source=fingerprint(item),
                               role=role,reward=y,judge=entry['verifier'])


@lru_cache(None)
def catalog():
    gate = v.read(GATE)
    bank = {}
    expected = []
    for info,p,text,answer in inputs():
        key = v.api.digest(info)
        require(key not in bank,'Duplicate pair')
        for case,item,y in cases(json.loads(text),answer):
            for role in ('public','terminal','heldout'):
                expected.append(dict(pair=info['pair'],start=info['initial'],case=case,
                                     source=fingerprint(item),role=role,reward=y,judge=info['verifier']))
        bank[key] = (dict(info,condition=key,bank=v.sha(GATE)),p,text)
    require(expected==gate and len(bank)==20,'Invalid compaction control set')
    return bank


def panel():
    rng = Random(4571)
    bank = catalog()
    for i in range(5):
        for key in rng.sample(sorted(bank),len(bank)):
            info = bank[key][0]
            for policy in rng.sample(trim.POLICIES,2):
                yield dict(info,trial=f"distance-{i}-{info['pair']}-{info['distance']}-{policy}",
                           arm=info['distance'],policy=policy,feedback='category',
                           limits=asdict(v.Limits(2,False,actions=10,requests=10)),
                           adapter=v.sha(Path(trim.__file__)),generator=v.sha(Path(__file__)))


def materialize(slot,root,prefix=None):
    require(slot in panel(),'Unknown pair or feedback')
    info,p,text = catalog()[slot['condition']]
    root.mkdir(parents=True,exist_ok=True)
    files = {}
    for key,raw in [('spec.md',trim.spec(p,'rewrite')),('patterns.json',text)]:
        path = root/key
        if not path.exists():
            path.write_bytes(raw.encode())
        require(v.sha(path)==fingerprint(raw),'Edited input')
        files[key] = path
    return (dict(task_id=p.name,deliverable='patterns.json'),files,
            trim.Grader(p,'rewrite',text,prefix),trim.Grader.replay)

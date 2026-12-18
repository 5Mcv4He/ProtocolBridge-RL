"""Re-seed shortest isolation with an actual overlong version, preserving the full target."""
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from . import wave_study as wave, wave_review
from .exchange import require,v,fingerprint


def embedded(seq,language):
    return sum(word in language for word in combinations(seq,len(language[0])))


@lru_cache(maxsize=1)
def seeds():
    folder = wave.ROOT/'wave-study'
    pools = {}
    for row in wave_review.audit(folder):
        d = v.read(folder/(row['trial']+'.json'))
        case = wave.inventory()[row['task']]
        text = case.start()
        candidates = []
        for step in d['trace']:
            if not step['executed']:
                continue
            a = step['action']
            if a['tool']=='edit':
                text = a['content']
            if a['tool']=='test':
                candidates.append((step['action_index'],text))
        if row['submitted']:
            candidates.insert(0,(0,d['submission']))
        for i,text in candidates:
            seq = case.parse(text.encode())
            if seq and case.objective(seq)=='long':
                pools.setdefault(case.name,[]).append((i!=0,row['trial'],i,text))
    result = {}
    for language,group in wave.catalog.unique():
        c = group[0]
        if c.name not in pools:
            continue
        # Prefer actual submissions, then original launch order and earliest public test.
        options = pools[c.name]
        _,trial,i,text = min(options)
        result[c.name] = dict(parent=trial,action=i,text=text,language=language,
            reducible=embedded(c.parse(text.encode()),language),
            any_reducible=any(embedded(c.parse(t.encode()),language) for _,_,_,t in options))
    require(len(result)==20,'Unexpected number of demonstrated separations')
    return result


def allocation():
    for i,(task,r) in enumerate(seeds().items()):
        c = wave.inventory()[task]
        for j in range(4):
            arm = ('Z4','R4','R8','Z8')[(j+i)%4]
            text = r['text'] if arm[0]=='R' else c.start()
            identity = dict(task=task,spec=fingerprint(c.spec()),initial=fingerprint(text),
                            verifier=v.api.digest(wave.session.identity(c)))
            yield dict(identity,trial=f'reduce-{i:02d}-{j}',arm=arm,kind=c.c.kind,variant=c.c.variant,
                       condition=v.api.digest(identity),origin=r['parent'],parent_action=r['action'],
                       feedback=wave.CAUSE,limits=vars(v.Limits(int(arm[1]),False)))


def materialize(slot,root,prefix=None):
    c = wave.inventory()[slot['task']]
    m,files,g,check = wave.session.materialize(c,root/c.name,prefix)
    if slot['arm'][0]=='R':
        text = seeds()[c.name]['text']
        p = root/c.name/'repair'/'events.json'
        p.parent.mkdir(exist_ok=True)
        if not p.exists():
            p.write_bytes(text.encode())
        require(p.read_bytes()==text.encode(),'Drifted start')
        files[p.name] = p
    require(v.sha(files['events.json'])==slot['initial'] and v.api.digest(g.binding)==slot['verifier'],
            'Unbound re-seed')
    return m,files,g,check


if __name__=='__main__':
    for name,r in seeds().items():
        print(name,r['parent'],r['action'],r['reducible'],int(r['any_reducible']))

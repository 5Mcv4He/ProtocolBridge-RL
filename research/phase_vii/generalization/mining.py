"""Mine macro candidates, never infer whole-module correctness from a surface match."""
import re
from collections import Counter,defaultdict
from .systems import TARGETS
from research.phase_vi.assets import require,pin

OUTPUT=re.compile(r"\bassign\s+([a-zA-Z_]\w*)\s*=\s*([^?;]{1,120})\?\s*([a-zA-Z_]\w*(?:\s*\[\s*[0-9: ]+\s*\])?)\s*:\s*(?:0|\d*'[dDhHbB]?0+)\s*;")


def inventory(db):
    revisions=defaultdict(list)
    for sha,f,r,k in db.execute("""select r.sha,s.family,s.reward,r.kind from revision r
        join session s on s.id=r.id where s.filename like '%.sv'"""):
        revisions[sha].append((f or '_',r,k))
    summary=Counter()
    for sha,body in db.execute('select sha,content from blob'):
        if sha not in revisions:
            continue
        require(pin(body)==sha,'Content address mismatch')
        hits=OUTPUT.findall(re.sub(r'//[^\n]*|/\*.*?\*/','',body,flags=re.S))
        summary.update(files=1,has_gate=int(bool(hits)),statements=len(hits))
        solved=sorted(set(f for f,r,k in revisions[sha] if r==1 and k=='submission'))
        families=sorted(set(f for f,r,k in revisions[sha]))
        for site in hits:
            if re.fullmatch(r"[\s\w&|!~()=<>\[\]:']+",site[1]):
                yield dict(sha=sha,gate=[re.sub(r'\s+','',s) for s in site],family=families,solved=solved)
    yield dict(stats=dict(summary))


def select(records):
    groups=defaultdict(list)
    for x in records:
        groups[tuple(x['gate'])].append(x)
    candidates=defaultdict(list)
    eligible=0
    for names,rows in groups.items():
        if len(set(names))<3 or not all(re.fullmatch(r'[a-zA-Z_]\w{0,24}',k) for k in names):
            continue
        if any(f in TARGETS or f.startswith(('axil','_','ahb')) for x in rows for f in x['family']):
            continue
        eligible+=1
        pool=[x for x in rows if x['solved']]
        if pool:
            chosen=min(pool,key=lambda x:x['sha'])
            candidates[chosen['solved'][0]].append(dict(sha=chosen['sha'],names=list(names)))
    selected=[]
    for k in range(max(map(len,candidates.values()))):
        for fam,pool in sorted(candidates.items()):
            if k<len(pool):
                selected.append(dict(family=fam,**sorted(pool,key=lambda x:x['sha'])[k]))
    return dict(distinct=len(groups),scalar_candidates=eligible,submitted_sites=len(selected),parents=selected[:48])

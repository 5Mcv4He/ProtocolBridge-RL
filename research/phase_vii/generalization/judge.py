"""Apply a single bounded model patch to the working design. Never execute whole completions."""
import re
import json
import sys
import time
from pathlib import Path
from collections import Counter,defaultdict
from .systems import targets,TARGETS,statement,invert,check
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import write,read

IDENT=r'[A-Za-z_]\w*'


def allowed(text,dst,source):
    text=text.strip()
    if len(text)>220 or not text.isascii():
        return False
    match=re.fullmatch(r'assign\s+'+re.escape(dst)+r'\s*=\s*([\w\s\[\]():?!&|<>~=\x27^+\-]+);',text)
    if not match:
        return False
    body=match[1]
    if re.search(r'(?<![=<>!])=(?!=)|\+\+|--|\w\s*\(|<<<|>>>', body):
        return False
    if any(int(n)>65535 for n in re.findall(r'\d+',body)):
        return False
    body=re.sub(r"\b(?:1|2|3|4|8|16|32)'[bhd][\da-fA-F]+\b","0",body)
    if "'" in body:
        return False
    names=set(re.findall(IDENT,body))
    return (dst not in names and names<=set(re.findall(IDENT,source)) and
            not names.intersection('module endmodule initial begin end always wire reg assign logic'.split()))


def assess(data,answer):
    tic=time.monotonic()
    require([x['id'] for x in data['test']]==[x['id'] for x in answer['rows']], 'Missing prediction')
    contexts={c.family:(c,g,c.source(legal[0])) for _,c,g,legal in targets()}
    cache={}
    singles=[]
    bundled=defaultdict(list)
    def verdict(g,ref,changes):
        if any(x[1] is None for x in changes):
            return dict(reward=None,category='invalid_patch')
        for target,patch in changes:
            ref=ref.replace(statement(ref,target),patch)
        h=(g.c.name,pin(ref))
        if h not in cache:
            results=[check(g,ref,stage) for stage in ('terminal','heldout')]
            y=[x['reward'] for x in results]
            cache[h]=dict(reward=None if None in y else min(y),
                category=results[0]['category'] if y[0]==y[1] else 'grid_disagreement',
                first=y[0],independent=y[1],source=h[1])
        return cache[h]
    for r,out in zip(data['test'],answer['rows'],strict=True):
        c,g,ref=contexts[r['object']]
        d=r['signal']
        target=statement(ref,d)
        locus=next(t for t in TARGETS[c.family] if t[0]==d)
        wrong=invert(target,locus[1 if r['locus']=='front' else 2])
        require(r['source']==pin(ref.replace(target,wrong)), 'Start version mismatch')
        text=out['text'].strip()
        patch=text if allowed(text,d,ref) else None
        pair=(d,patch)
        z=verdict(g,ref,[pair])
        singles.append(dict(id=r['id'],family=r['group'],object=c.family,site=d,info=r['rule'],
            locus=r['locus'],well_formed=patch is not None,exact=text==target,
            unchanged=re.sub(r'\s+','',text)==re.sub(r'\s+','',wrong),**z))
        bundled[c.family,r['locus'],r['rule']].append(pair)
    merged=[]
    for (family,locus,info),patches in bundled.items():
        c,g,ref=contexts[family]
        require(len(patches)==len({x for x,y in patches})==2,'Need both sites')
        merged.append(dict(object=family,locus=locus,info=info,**verdict(g,ref,patches)))
    return dict(single=singles,merged=merged,simulated=len(cache),seconds=time.monotonic()-tic)


def stats(rows):
    return dict(n=len(rows),passed=sum(r['reward']==1 for r in rows),
        categories=Counter(r['category'] for r in rows),
        by_locus={k:sum(r['reward']==1 and r['locus']==k for r in rows) for k in ('front','back')})


if __name__=='__main__':
    job=Path(sys.argv[1])
    answer=read(job/'result.json')
    data=read(job.parent/answer['plan']['test'])
    report=assess(data,answer)
    write(job/'grade.json',report)
    for k in ['single','merged']:
        for info in ['system','note']:
            print(job.name,k,info,stats([r for r in report[k] if r['info']==info]))

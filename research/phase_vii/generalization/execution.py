"""Bridge the diagnostic policy to executable RTL, with independent scoring.

Truth in a repair episode is always the external oracle, never an arbitrary
mutant. Other hidden versions in localization trials are counterfactuals.
"""
import itertools
import sys
from pathlib import Path
from collections import Counter
from research.phase_vi.pipeline import read,write
from research.phase_vi.assets import pin,require
from .cores import CORES,stimuli
from .pins import simulate
from .systems import targets,TARGETS,statement,invert,check
from .adaptive import branches


def validate(panel):
    rows=[]
    designs={c.family:(c,g,c.source(l[0])) for _,c,g,l in targets()}
    cores={c.name:c for c in CORES}
    for record in panel:
        name=record['object']
        for k,variant in enumerate(record['variants']):
            if name in cores:
                obj=cores[name]
                src=obj.rtl(tuple(i for i in range(2) if k>>i&1))
                require(pin(src)==variant['sha'],'Circuit changed')
                scores=[]
                for seed in (11461,88119):
                    vectors=list(stimuli(seed,96))
                    measured,seconds=simulate(src,vectors)
                    golden=list(obj.oracle(vectors))
                    errors=sum(x!=y for x,y in zip(measured,golden,strict=True))
                    scores.append(dict(reward=int(not errors),errors=errors,events=len(golden),
                        transcript=pin(str(measured)),seconds=seconds))
            else:
                c,g,src=designs[name]
                for (site,*operands),idx in zip(TARGETS[name],divmod(k,3),strict=True):
                    if idx:
                        old=statement(src,site)
                        src=src.replace(old,invert(old,operands[idx-1]))
                require(pin(src)==variant['sha'],'Wrong version')
                scores=[check(g,src,stage) for stage in ('terminal','heldout')]
            require(all(x['reward'] in (0,1) for x in scores),'Scoring unavailable')
            require(k!=0 or all(x['reward']==1 for x in scores),'Reference rejected')
            rows.append(dict(object=name,variant=k,sha=variant['sha'],scores=scores))
    return rows


def replay(panel,checks,questions,logits,mode):
    verdicts={(x['object'],x['variant']):[y['reward'] for y in x['scores']] for x in checks}
    actions={}
    for name in (mode,'identify'):
        for q,(a,b) in zip(questions[name],logits[name],strict=True):
            actions[name,q['key'],q['bit'],q.get('row')]=int(a<b)
    for record in panel:
        obj=record['object']
        for n,trial in enumerate(record['trials']):
            key=obj+'/'+str(n)
            ref=trial['ids'].index(0)
            rows=trial['matrix']
            init=rows[ref][0]
            ids=[i for i,r in enumerate(rows) if r[0]==init]
            query=actions[mode,key,init,None]+1
            survivor=None
            if rows[ids[0]][query]!=rows[ids[1]][query]:
                # Only read the localization answer after a differentiating query.
                # For this binary readout the true row and observed pin identify
                # the same node. Neither the true row nor the patch ID is in its text.
                obs=rows[ref][query]
                node,=[i for i in ids if rows[i][query]==obs]
                survivor=trial['ids'][ids[actions['identify',key,init,node]]]
            score=verdicts[obj,survivor] if survivor is not None else None
            yield dict(key=key,query=query,selected=survivor,passed=score==[1,1],
                exact=survivor==0,group=record['group'],scores=score)


if __name__=='__main__':
    records=read(Path(sys.argv[1]))
    checks=validate(records)
    print(len(checks),Counter(tuple(x['reward'] for x in r['scores']) for r in checks))
    print('Accepted alternatives',[(r['object'],r['variant']) for r in checks
          if r['variant'] and any(x['reward']==1 for x in r['scores'])])
    write(Path(sys.argv[2]),checks)

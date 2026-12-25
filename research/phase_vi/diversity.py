"""Separate tasks, finite acceptance sets and conservative source connections."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
import json

from .assets import require
from .clocked import WORDS
from .factory import identity
from .pipeline import database, read, write


def index(db,observed,gates):
    """All minimal accepted tuples. The result stores only their hashes and counts."""
    groups=defaultdict(list)
    reports={}
    for folder in sorted(gates.glob('seq_*')):
        if not (folder/'gate').exists():
            require((folder/'review').exists(),'Incomplete gate')
            continue
        g=read(folder/'gate')
        seq=[]
        edges=[]
        for parent,h in zip(g['parents'],g['behaviors'],strict=True):
            sha=parent['sha']
            v=read(observed/'results'/(sha+'.json'))
            require(v['sha']==sha and identity(v['values'])==h,'Modified observation')
            seq.append(v['values'])
            evidence=db.execute("""select distinct lineage,id,task from session join revision using(id)
                                    where sha=? order by id""",(sha,)).fetchall()
            require(any(k==parent['id'] for _,k,_ in evidence),'Wrong ancestor')
            for line,key,task in evidence:
                edges.extend([('ancestor',key),('task',task),('group',line or 'unresolved')])
        ans=[(w,int(x,2),int(y,2)) for w,x,y in zip(WORDS,*seq,strict=True) if x!=y]
        shortest=[a for a in ans if len(a[0])==len(ans[0][0])]
        require(g['length']==len(ans[0][0]) and len(shortest)==g['solutions'],'Wrong optimum')
        key=g['name']
        record=dict(family=g['parents'][0]['family'],length=g['length'],solutions=len(shortest),
                    answers=identity(shortest),words=identity([w for w,_,_ in shortest]),
                    parents=g['parents'],evidence=identity(g))
        reports[key]=record
        for edge in set(edges+[('answers',record['answers'])]):
            groups[edge].append(key)
    links={k:k for k in reports}

    def component(k):
        while k!=links[k]:
            links[k]=links[links[k]]
            k=links[k]
        return k

    for group in groups.values():
        for k in group[1:]:
            a,b=component(group[0]),component(k)
            links[max(a,b)]=min(a,b)
    for k,row in reports.items():
        row['connected']=component(k)
    return reports


def describe(records):
    result={}
    for field in ('family','answers','words','connected'):
        c=Counter(x[field] for x in records.values())
        result[field]=dict(distinct=len(c),largest=max(c.values(),default=0))
    return result


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    for key in ('index','observations','tasks','output'):
        cli.add_argument(key,type=Path)
    opt=cli.parse_args()
    with database(opt.index) as db:
        records=index(db,opt.observations,opt.tasks)
        write(opt.output,records)
        print(describe(records))

"""Counterfactual transfer of synchronous control, without giving starting expressions."""
from collections import Counter
import itertools
from pathlib import Path
from random import Random
import sys
from .priority_cores import CIRCUITS,stream
from .pins import simulate
from .judge import allowed
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import read,write


def text(fields,winner,reverse,mode,source=''):
    dest,keep,a,u,b,v=fields
    events=[(a,u),(b,v)]
    if reverse:
        events.reverse()
    high=b if winner else a
    if mode=='reword':
        spec=' '.join(f'On {name} take {value}.' for name,value in events)
        spec+=f' With simultaneous events prefer {high}. With none retain {keep}.'
    else:
        spec=' '.join(f'If {name} is high, select {value}.' for name,value in events)
        spec+=f' Priority on conflict: {high}. Default: {keep}.'
    return (source+f'Write the missing next-state logic for {dest}. '+spec+
            f' Output exactly one Verilog assignment assign {dest} = expression;')


def solution(fields,winner,alternative=False):
    dst,old,a,x,b,y=fields
    if winner:
        a,x,b,y=b,y,a,x
    if alternative:
        return f'assign {dst} = ({b} && !{a}) ? {y} : {a} ? {x} : {old};'
    return f'assign {dst} = {a} ? {x} : {b} ? {y} : {old};'


def curriculum():
    rng=Random(77035)
    result={'ordered':[],'priority':[]}
    names='drop set_bit arm halt update wr rd tick trigger enable ready dispatch reset_q clear done release_q valid hit last flush stall ack_q busy fire take abort_q'.split()
    data='temp result_q lane stage head data_q cache line src bus ptr value_q sum diff pending_q status tag shadow limit low high tx rx'.split()
    indices=list(range(96))
    rng.shuffle(indices)
    for j in range(96):
        a,b=rng.sample(names,2)
        old,x,y=rng.sample(data,3)
        if j%3==0:
            x='0'
        elif j%3==1:
            y='1'
        dest=old+'_next'
        f=(dest,old,a,x,b,y)
        for winner in (0,1):
            for arm in result:
                # Within an object, one arm sees the same clause order under both
                # priorities. The other always gets the winner as the first clause.
                order=winner if arm=='ordered' else indices[j]%2
                result[arm].append(dict(group=j,fields=list(f),priority=winner,
                    prompt=text(f,winner,order,'slice'),answer=solution(f,winner)))
    require([r['answer'] for r in result['priority']]==[r['answer'] for r in result['ordered']],'Label drift')
    return result


def tasks():
    items=[]
    for c in CIRCUITS:
        for mode,winner,order in itertools.product(('slice','module','reword'),(0,1),(0,1)):
            src='' if mode=='slice' else c.function+'\n'+c.rtl('/*UPDATE*/')
            items.append(dict(id=f'{c.name}/{mode}/{winner}/{order}',object=c.name,mode=mode,
                priority=winner,order=order,prompt=text(c.field,winner,order,mode,src)))
    return dict(test=items)


def qualification():
    receipts=[]
    for c in CIRCUITS:
        for seed in (61253,95917):
            seq=list(stream(seed))
            gold=[list(c.model(seq,first)) for first in (True,False)]
            ties=sum(x!=y for x,y in zip(*gold,strict=True))
            require(ties>0,'No policy distinction')
            for winner,alt in itertools.product((0,1),(False,True)):
                src=c.rtl(solution(c.field,winner,alt))
                actual,elapsed=simulate(src,seq)
                require(actual==gold[winner] and actual!=gold[1-winner],'Policy or oracle error')
                receipts.append(dict(object=c.name,seed=seed,priority=winner,alt=alt,
                    source=pin(src),steps=len(seq),disagreements=ties,signature=pin(str(actual)),seconds=elapsed))
    return receipts


def grade(rows):
    cache={}
    expected={}
    out=[]
    circuits={c.name:c for c in CIRCUITS}
    for item,row in zip(tasks()['test'],rows,strict=True):
        require(item['id']==row['id'],'Wrong prompt')
        c=circuits[item['object']]
        line=row['text'].strip()
        src=c.rtl(line)
        status=dict(id=item['id'],passed=False,category='format')
        if allowed(line,c.field[0],c.rtl('')):
            scores=[]
            for seed in (61253,95917):
                key=pin(src),seed
                if key not in cache:
                    try:
                        values,_=simulate(src,list(stream(seed)))
                    except (ValueError,RuntimeError) as exc:
                        if not str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
                            raise
                        values=None
                    cache[key]=values
                if cache[key] is None:
                    status['category']='compile_or_unknown'
                    break
                for w in [0,1]:
                    if (c.name,seed,w) not in expected:
                        expected[c.name,seed,w]=list(c.model(list(stream(seed)),not w))
                scores.append([sum(a!=b for a,b in zip(cache[key],expected[c.name,seed,w],strict=True))
                               for w in (item['priority'],1-item['priority'])])
            if len(scores)==2:
                ok=all(x==0 for x,y in scores)
                opposite=all(y==0 for x,y in scores)
                status.update(passed=ok,category='pass' if ok else 'opposite' if opposite else 'other',
                              errors=scores,sha=pin(src))
        out.append(status)
    return dict(rows=out,executions=len(cache))


if __name__=='__main__':
    job=Path(sys.argv[1])
    if len(sys.argv)>2:
        write(job/'precedence.json',curriculum())
        write(job/'arbitration2.json',tasks())
        write(job/'precheck.json',qualification())
    else:
        result=grade(read(job/'result.json')['rows'])
        print(job.name,Counter((x['id'].split('/')[1],x['category']) for x in result['rows']))
        write(job/'grade.json',result)

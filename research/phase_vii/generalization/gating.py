"""Learn from a regression: forwarding data outside the legal response window."""
import re
from pathlib import Path
from collections import Counter
import sys
from .systems import targets,statement,check
from .curriculum import instruction
from .pins import simulate
from .judge import allowed
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write

# Each operand description is local expert assistance, never used as the evaluator.
SITES={
 'queue':('level','count','clear low'),
 'router_ownership':('payload','data','any bit of valid high'),
 'token_fanout':('payload','held','any bit of sent high'),
 'packet_merge':('take','choice','rst low and allow high'),
 'spmi':('word_out','saved','full high'),
 'lin_service':('word_out','saved','full high'),
 'uart_spool':('tx','frame[0]','busy high'),
 'bus_controller':('r0','a','rst low'),
 'swd':('word_out','payload','done high and error low and ack equal to 1'),
 'finite_ahb_apb_v1':('hrdata','returned','rst low and state equal to RESP and error_q low and write_q low'),
 'axil_to_apb4_decoupled_004':('pwdata','word_q','pwrite high'),
 'axil_to_apb4_router_002':('psel','destination','active high')
}


def label(dest,sig,rule,idle):
    return f'Forward {sig} to {dest} only when {rule}. Otherwise drive {idle}.'


def train(parents):
    groups={'invert':[],'exposure':[]}
    for j,r in enumerate(parents):
        dest,gate,data=r['names']
        cond='inhibit' if j%2 else 'qualify'
        require(cond not in r['names'],'Signal collision')
        for i in range(4):
            expr=[gate,'!'+gate,gate+' && !'+cond,gate+' && '+cond][i]
            meaning=[gate+' high',gate+' low',gate+' high and '+cond+' low',
                     gate+' high and '+cond+' high'][i]
            answer=f'assign {dest} = {expr} ? {data} : 0;'
            flipped=expr[1:] if i==1 else '!'+expr
            for arm in groups:
                missing=arm=='exposure' and (i+j)%2==0
                body=data if missing else f'{flipped} ? {data} : 0'
                start=f'assign {dest} = {body};'
                text=label(dest,data,meaning,0)+'\n'+start+'\n'+instruction(dest)
                groups[arm].append(dict(group=j,i=i,prompt=text,answer=answer,
                    start=start,missing=missing))
    require([r['answer'] for r in groups['invert']]==[r['answer'] for r in groups['exposure']],'Dose drift')
    return groups


def validate_labels(parents):
    groups=train(parents)
    receipts=[]
    for j,r in enumerate(parents):
        dst,g,d=r['names']
        cond='inhibit' if j%2 else 'qualify'
        # Simulate all 8 binary input combinations. These microcontracts give
        # the gate one bit, independent of widths in the historical parent.
        for i in range(4):
            expected=[]
            for k in range(8):
                flag,extra,datum=k&1,(k>>1)&1,k>>2
                expected.append(int(datum and (flag,not flag,flag and not extra,flag and extra)[i]))
            lines=[groups['invert'][4*j+i]['answer']]+sorted(set(v[4*j+i]['start'] for v in groups.values()))
            for n,line in enumerate(lines):
                src=(f'module target(input clk,rst,input [15:0] d,output [15:0] y);\n'
                     f'wire {dst}; wire {g}=d[0],{cond}=d[1],{d}=d[2];\n'
                     +line+f'\nassign y={dst};\nendmodule')
                out,_=simulate(src,[(0,k) for k in range(8)])
                require((out==expected)==(n==0),'Labeled gate error')
                receipts.append(dict(group=j,i=i,source=pin(src),answer=not n,output=out))
    return receipts


def exercise(validate=False):
    tests=[]
    controls=[]
    for family,c,g,legal in targets():
        ref=c.source(legal[0])
        dst,data,rule=SITES[c.family]
        old=statement(ref,dst)
        head,condition=old.split(' = ')
        cond,right=condition.split('?',1)
        idle=int(c.family=='uart_spool')
        for defect,new in [('unguarded',f'{head} = {data};'),('invert',f'{head} = !({cond.strip()}) ?'+right)]:
            src=ref.replace(old,new)
            if validate:
                checks=[check(g,src,k) for k in ('terminal','heldout')]
                require(all(x['category']=='transition_mismatch' for x in checks),str((c.family,defect,checks)))
                controls.append(dict(obj=c.family,defect=defect,scores=checks))
            for mode in ('system','note','slice'):
                intro=(c.spec().split('Submit ')[0].split('module target')[0].strip() if mode=='system'
                       else label(dst,data,rule,idle))
                code=src if mode!='slice' else new
                prompt=intro+'\n'+code+'\n'+instruction(dst)
                tests.append(dict(id=f'{c.family}/{defect}/{mode}',object=c.family,group=family,mode=mode,
                                  defect=defect,prompt=prompt,init=pin(src)))
    return dict(test=tests,controls=controls)


def grade(answers):
    jobs={c.family:(g,c.source(l[0])) for _,c,g,l in targets()}
    cache={}
    rows=[]
    for t,y in zip(exercise()['test'],answers,strict=True):
        require(t['id']==y['id'],'Incomplete generation')
        obj=t['object']
        dst=SITES[obj][0]
        g,ref=jobs[obj]
        line=y['text'].strip()
        row=dict(id=t['id'],passed=False,category='format')
        if allowed(line,dst,ref):
            src=ref.replace(statement(ref,dst),line)
            key=pin(src)
            if key not in cache:
                cache[key]=[check(g,src,s) for s in ('terminal','heldout')]
            a,b=cache[key]
            row.update(passed=a['reward']==b['reward']==1,sha=key,unchanged=key==t['init'],
                       scores=[a['reward'],b['reward']],category=a['category']
                       if a['category']==b['category'] else 'disagreement')
        rows.append(row)
    return dict(rows=rows)


if __name__=='__main__':
    path=Path(sys.argv[1])
    if len(sys.argv)>2:
        parents=read(path/'mined.json')['parents']
        write(path/'window-test.json',exercise(True))
        write(path/'window-check.json',validate_labels(parents))
        write(path/'window-train.json',train(parents))
    else:
        result=grade(read(path/'result.json')['rows'])
        write(path/'grade.json',result)
        print(path.name,Counter(r['id'].split('/',1)[1] for r in result['rows'] if r['passed']))

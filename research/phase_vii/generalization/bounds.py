"""Transfer a frozen interval repair to six real multicycle designs, with no refit."""
from collections import Counter
from pathlib import Path
import sys
from . import repeat_edges as edge,contracts,interval,literals,whole,pins,rebuild
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write

# key, original predicate, signal, width, first, last, largest reachable, semantic role
RULES=[
 ('queue','count < 3','count',2,0,2,3,'there is storage space before any simultaneous removal'),
 ('swd','offset>=2 && offset<=4','offset',6,2,4,38,'an ACK bit is sampled'),
 ('swd','offset>=5 && offset<=36','offset',6,5,36,38,'the position is a payload bit in a successful transfer'),
 ('sampled_receiver','left!=0','left',2,1,2,2,'the capture is busy, before applying reset'),
 ('page_ingress','pos==2 || pos==3','pos',3,2,3,4,'the accepted byte contributes to the payload sum'),
 ('window_watchdog','age >= 2','age',3,2,4,4,'the active timer should assert state_bit'),
 ('display_monitor','pos == 4','pos',3,0,3,4,'the current pixel is not the final pixel of a line'),
]
D='in_region'


def assemble(src,x,width,old):
    require(src.count(old)==1 and D not in src,'Unpinned site')
    src=src.replace(old,'!'+D if old=='pos == 4' else D)
    lines=src.splitlines(keepends=True)
    index,=[i for i,line in enumerate(lines) if line.startswith('logic ') and x in line.split(';')[0].replace(',',' ').split()]
    lines.insert(index+1,'wire '+D+';\n@GATE@\n')
    return ''.join(lines)


def cases():
    for i,rule in enumerate(RULES):
        name,old,x,w,lo,hi,cap,note=rule
        group=[(m,c,c.source(keys[0])) for m,c,keys in edge.tasks()
               if c.family==name and not c.observer and (name!='sampled_receiver' or 'two_' in c.name)]
        for mod,c,src in (group[0],group[-1]):
            key=c.name+'/'+str(i)
            yield key,mod,c,rule,assemble(src,x,w,old)


def data():
    rows=[]
    for key,m,c,rule,template in cases():
        name,old,x,w,lo,hi,cap,note=rule
        draft=template.replace('@GATE@',f'assign {D} = {x} == {lo};')
        for role in ('implicit','inclusive','boundary','count','isolated'):
            info=f'{x} ranges from 0 to {cap} in operation. Set {D} when '+note+'.'
            if role=='implicit':
                summary=c.spec()+'\n'+draft+'\n'+info
            else:
                desc=interval.requirement(x,lo,hi,'boundary' if role=='isolated' else role)
                desc=desc.replace('6-bit',str(w)+'-bit')
                summary=desc if role=='isolated' else draft+'\n'+desc
            rows.append(dict(id=key+'/'+role,group=name,role=role,
                        prompt=interval.request(x,D,lo,summary),starter=pin(draft)))
    require(len(rows)==70 and not {(r[4],r[5]) for r in RULES}.intersection(
            tuple(v['bounds']) for v in interval.train()['explicit']),'Seen interval or changed cohort')
    return dict(test=rows)


def value(c,mod,rule,template,line):
    name,_,x,w,lo,hi,cap,_=rule
    result=dict(answer=pin(line),passed=False,module=False,category='invalid')
    if not literals.accept(line,x,D):
        return result
    core=whole.HEADER+f'\nwire [{w-1}:0] {x}=d[{w-1}:0];\nwire {D};\n'+line+'\nassign y='+D+';\nendmodule'
    try:
        trace=pins.simulate(core,[(0,i) for i in range(1<<w)])[0]
    except ValueError as exc:
        if not str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
            raise
        return dict(result,category='compile_or_unknown')
    errors=[i for i,v in enumerate(trace) if v!=int(lo<=i<=hi)]
    src=template.replace('@GATE@',line)
    scores=rebuild.diagnostic(contracts.verifier(mod,c),src)
    result.update(errors=errors,source=pin(src),scores=[s['category'] for s in scores],category='terminal')
    if any(s['reward']!=1 for s in scores):
        return result
    stress=edge.inspect(src,edge.repeated(mod,c))
    result.update(stress=stress,category='repeat')
    if not stress['errors']:
        exact=not any(i<=cap for i in errors)
        result.update(passed=exact,module=True,category='pass' if exact else 'local')
    return result


def controls():
    rows=[]
    for key,m,c,rule,template in cases():
        _,_,x,_,lo,hi,_,_=rule
        checks=[value(c,m,rule,template,text) for text in [
            interval.solution(x,D,lo,hi),f'assign {D} = {x} == {lo};',
            interval.solution(x,D,lo,hi-1),interval.solution(x,D,lo+1,hi)]]
        require(checks[0]['passed'] and all('transition_mismatch' in r.get('scores',[]) for r in checks[1:]),
                'Weak control '+key+' '+str([r.get('scores') for r in checks]))
        rows.append(dict(key=key,checks=checks))
    return rows


def grade(answers):
    tasks={key:(c,m,rule,template) for key,m,c,rule,template in cases()}
    rows=[]
    cache={}
    for t,y in zip(data()['test'],answers,strict=True):
        require(t['id']==y['id'],'Unmatched output')
        key=t['id'].rsplit('/',1)[0]
        line=y['text'].strip()
        if (key,line) not in cache:
            cache[key,line]=value(*tasks[key],line)
        rows.append(dict(id=t['id'],**cache[key,line]))
    return dict(rows=rows)


def analysis(runs,control,parents,validate):
    from .review import model
    if validate:
        require(controls()==control,'Control changed')
    train,test=interval.train(),data()
    earlier={r['run'].replace('interval-','bounds-'):r for r in parents}
    require(set(earlier)=={r['run'] for r in runs} and len(runs)==5,'Wrong panel')
    out={}
    for run in runs:
        x=model(run,{'interval-fit.json':train,'bounds-test.json':test},'sft')
        p=earlier[run['run']]
        cfg=x['plan']
        require(cfg['arm']=='base' and x['steps']==0 and cfg['max_tokens']==64
                and x['weights']==p['result']['weights']
                and cfg.get('start')==(p['run'] if p['result'].get('adapter') else None)
                and cfg.get('adapter')==p['result'].get('adapter'),'Unmatched adapter')
        if validate:
            require(grade(x['rows'])==run['grade'],'Score drift')
        by={}
        for t,y,r in zip(test['test'],x['rows'],run['grade']['rows'],strict=True):
            require(t['id']==y['id']==r['id'] and r['answer']==pin(y['text'].strip()),'Answer drift')
            b=by.setdefault(t['role'],Counter())
            b.update(n=1,local_and_system=r['passed'],system=r['module'],exact=r.get('errors')==[])
            b[t['group']]+=int(r['passed'])
        out[run['run']]=by
    return out


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        control=controls()
        write(d/'bounds-check.json',control)
        panel=data()
        write(d/'bounds-test.json',panel)
        print(len(control),len(set(x['prompt'] for x in panel['test'])))
    else:
        score=grade(read(d/'result.json')['rows'])
        write(d/'grade.json',score)
        print(d.name,Counter(r['category'] for r in score['rows']))

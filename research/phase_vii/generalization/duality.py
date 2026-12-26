"""Transfer both clocked and combinational ownership errors to new devices."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import read,write
from . import applied,holdpins,driver,owner_tool,whole,pins,ownership,interval


def devices():
    for obj,(wire,note,_) in holdpins.DEVICES.items():
        state={'baud':'fraction','ramp':'value','deglitch':'votes','gearbox':'phase'}[obj]
        yield obj,holdpins.body(obj,0,0),'perform',state,note
    for obj,(x,w,lo,sizes,note,_) in applied.OBJECTS.items():
        yield obj,applied.source(obj,interval.solution(x,w,lo,lo+sizes[0]-1)),w,x,note


def cases():
    for obj,src,gate,state,note in devices():
        src=src.replace('wire '+gate+' =','wire '+gate+';\nassign '+gate+' =')
        src=src.replace('wire '+gate+';','logic '+gate+';')
        before,body=src.split('assign '+gate+' =')
        line,rest=body.split(';',1)
        good=before+'always_comb begin\n  '+gate+' ='+line+';\nend'+rest
        for mode in ('clock','comb'):
            if mode=='clock':
                extra=gate+" <= 1'b0;"
                anchor='always @(posedge clk) begin'
            else:
                extra=state+' = 0;'
                anchor='always_comb begin'
            stub=anchor+'\n  if (rst) begin\n    @EXTRA@\n  end'
            template=good.replace(anchor,stub)
            require(template.count('@EXTRA@')==1,'Unknown owner')
            yield obj,mode,note,template.replace('@EXTRA@',extra),template.replace('@EXTRA@',''),extra


def data():
    out=[]
    for obj,mode,note,bad,clean,extra in cases():
        for k in ('plain','pinpoint','clean'):
            detail=('\nRemove this redundant assignment and no other statement: '+extra) if k=='pinpoint' else ''
            prompt=driver.prompt(note,clean if k=='clean' else bad,detail)
            out.append(dict(id=f'{obj}/{mode}/{k}',prompt=prompt))
    require(len(out)==len({t['prompt'] for t in out})==48,'Duplicated identity')
    return dict(test=out)


def evaluate(obj,src,seed):
    if not whole.permitted(src):
        return dict(category='invalid')
    tags,rc=ownership.tags(src)
    if rc!='accepted' or driver.ISSUES.intersection(tags):
        return dict(category='lint',tags=tags)
    if obj in holdpins.DEVICES:
        seq=list(holdpins.stimulus(seed))
        expected=list(holdpins.oracle(obj,seq,0))
    else:
        seq=list(applied.stream(seed))
        expected=list(applied.oracle(obj,applied.OBJECTS[obj][3][0],seq))
    try:
        obs,_=pins.simulate(whole.ports.strip_comments(src),seq)
    except ValueError as exc:
        if not str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
            raise
        return dict(category='inconclusive')
    return dict(category='pass' if obs==expected else 'mismatch',wave=pin(str(obs)),
                errors=sum(u!=v for u,v in zip(obs,expected,strict=True)))


def choices():
    for obj,mode,note,bad,clean,_ in cases():
        require('BLKANDNBLK' in ownership.tags(bad)[0],'Injected error did not fire '+obj+mode)
        require(evaluate(obj,clean,1405)['category']=='pass','Invalid control '+obj+mode)
        for k,text in [('raw',bad),('clean',clean)]:
            history,selected=owner_tool.choose(text,lambda x:evaluate(obj,x,1405)['category'])
            yield dict(id=f'{obj}/{mode}/{k}',source=pin(text),attempts=history,
                       selected=pin(selected) if selected else None),obj,selected


def grade(answers):
    check=lru_cache(None)(evaluate)
    starters={f'{obj}/{mode}':(bad,clean) for obj,mode,_,bad,clean,_ in cases()}
    rows=[]
    for t,y in zip(data()['test'],answers,strict=True):
        key=t['id']
        require(key==y['id'],'Wrong identifier')
        obj=key.split('/')[0]
        bad,clean=starters[key.rsplit('/',1)[0]]
        text=y['text'].strip()
        res=check(obj,text,88331)
        rows.append(dict(id=key,source=pin(text),same=text==(clean if key.endswith('/clean') else bad),
                         exact=text==clean,passed=res['category']=='pass',**res))
    return dict(rows=rows)


def analysis(runs,get,validate):
    from .review import model
    freeze=get('duality-public.ndjson.gz')
    evidence=get('duality-tool.ndjson.gz')
    tally=Counter()
    if validate:
        require(list(tool(freeze))==evidence,'Tool drift')
    for a,b in zip(freeze,evidence,strict=True):
        require(a['id']==b['id'] and a['selected']==b['source'],'Wrong selection')
        tally[a['id'].split('/')[-1]]+=int(b['category']=='pass')
    parent={x['run'].replace('driver','duality'):x for x in get('driver.ndjson.gz')}
    require(len(runs)==5 and {r['run'] for r in runs}==set(parent),'Unexpected trial')
    out={}
    for r in runs:
        x=model(r,{'driver-fit.json':driver.synthetic()[0],'duality-test.json':data()},'module_fit')
        prev=parent[r['run']]
        cfg=x['plan']
        require(x['weights']==prev['result']['weights'] and cfg.get('adapter')==prev['result'].get('adapter')
                and cfg.get('start')==(prev['run'] if 'adapter' in prev['result'] else None)
                and x['steps']==0 and cfg['max_tokens']==cfg['short_tokens']==1280,'Model drift')
        if validate:
            require(grade(x['rows'])==r['grade'],'Rescore mismatch')
        b=out.setdefault(r['run'],{})
        for t,y,g in zip(data()['test'],x['rows'],r['grade']['rows'],strict=True):
            require(y['id']==t['id']==g['id'] and pin(y['text'].strip())==g['source'],'Answer drift')
            _,mode,role=t['id'].split('/')
            group=b.setdefault(role,Counter())
            group.update(n=1,success=g['passed'],exact=g['exact'],same=g['same'])
            group[mode]+=g['passed']
            group[g['category']]+=1
    return dict(tool=tally,models=out)


def tool(freeze):
    for (r,obj,text),f in zip(choices(),freeze,strict=True):
        require(r==f,'Public selection drift')
        res=evaluate(obj,text,88331) if text else dict(category='abstain')
        yield dict(id=r['id'],source=r['selected'],**res)


if __name__=='__main__':
    from .holdout import REPORT
    from ..archive import save
    d=Path(sys.argv[1])
    if sys.argv[-1]=='freeze':
        save(REPORT/'duality-public.ndjson.gz',[r for r,_,_ in choices()])
        write(d/'duality-test.json',data())
    elif sys.argv[-1]=='test':
        from .qualification import files
        rows=list(tool(files('duality-public')))
        print(Counter(r['category'] for r in rows))
        save(REPORT/'duality-tool.ndjson.gz',rows)
    else:
        report=grade(read(d/'result.json')['rows'])
        write(d/'grade.json',report)
        print(d.name,Counter(r['id'].split('/')[-1] for r in report['rows'] if r['passed']))

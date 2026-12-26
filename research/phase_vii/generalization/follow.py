"""Replay transfer studies with frozen model identities and exact public information."""
from collections import Counter,defaultdict
from pathlib import Path
from ..archive import digest,load
from research.phase_vi.assets import require,pin


def repeat(runs):
    from ..transfer import transfer
    from .review import model,check_scores
    data=transfer(list(load('wave')),list(load('transfer')))
    r,=runs
    x=model(r,{'extend.json':data},'decision')
    cfg=x['config']
    require(r['run']=='mix-942' and (cfg['arm'],cfg['size'],cfg['seed'])==('both','15',942),
            'Unexpected repeat')
    return {k:dict(n=len(v),correct=sum(check_scores(data['test'][k],v))) for k,v in x['scores'].items()}


def decide(runs,get,validate):
    from . import contest,interaction
    from .review import signature
    parents={r['run']:r for r in load('learning')}
    repeat_run,=get('repeat.ndjson.gz')
    parents['mix-942']=repeat_run['result']
    aliases={'mix1':'transfer15-both','mix2':'mix-942','match':'eval15-712-binding'}
    require(len(runs)==6 and len({r['run'] for r in runs})==6,'Missing policies')
    grouped={}
    for key in ('twin','other'):
        panel=get(key+'-panel.ndjson.gz')
        raw=get(key+'.ndjson.gz')
        if validate:
            require(contest.compare(key,{r['run']:r['result']['rows'] for r in raw})==panel,'Probe drift')
        chosen=[]
        for name,parent in aliases.items():
            r,=[r for r in runs if r['run']=='choose-'+key+'-'+name]
            cfg=r['result']['config']
            require(Path(cfg['parent']).name==parent and cfg['adapter']==parents[parent]['adapter']
                    and r['result']['weights']==parents[parent]['weights']
                    and cfg['code']==digest(Path(__file__).with_name('operator_agent.py'))
                    and cfg['panel']==key+'-panel.json' and cfg['digest']==signature(panel),'Policy drift')
            chosen.append(r)
        grouped[key]=interaction.summarize(key,panel,raw,chosen)
    return grouped


def check_schedule(name,runs):
    profiles={'whole':('15','ordered','priority'),'mini':('05','ordered','priority'),
              'big':('3','ordered','priority'),'smallp':('05','ordered','priority'),
              'largep':('3','ordered','priority'),'prio':('15','ordered','priority'),
              'block':('15','hidden','measured'),'assembly':('15','bare','frame')}
    size,*arms=profiles[name]
    expect={name+'-base':(712,'base')}
    for seed in ((712,942) if size=='15' else (712,)):
        for a in arms:
            expect[f'{name}-{seed}-{a}']=(seed,a)
    require(len(runs)==len(expect) and {r['run'] for r in runs}==set(expect),'Job set drift')
    require(len({r['result']['weights'] for r in runs})==1,'Base weights differ')
    for r in runs:
        cfg=r['result']['plan']
        cap={'block':112,'prio':64,'smallp':64,'largep':64}.get(name,1280)
        require(cfg['size']==size and (cfg['seed'],cfg['arm'])==expect[r['run']]
                and cfg['lr']==5e-5 and cfg['max_tokens']==cap and 'adapter' not in cfg and
                cfg.get('short_tokens')==({'assembly':1280,'whole':448,'mini':448,'big':448}.get(name)),
                'Training schedule drift')


def per_mode(tests,run):
    modes=defaultdict(list)
    for t,r,y in zip(tests,run['grade']['rows'],run['result']['rows'],strict=True):
        require(t['id']==r['id']==y['id'] and r['sha']==pin(y['text'].strip()),'Wrong assignment')
        modes[t['mode']].append((t,r,y))
    result={}
    for mode,rows in modes.items():
        by=Counter()
        texts=defaultdict(list)
        for t,r,y in rows:
            by[t['object']]+=int(r['passed'])
            texts[t['object'],t.get('order',0)].append((r,y))
        result[mode]=dict(n=len(rows),success=sum(by.values()),by_object=dict(by),
             categories=dict(Counter(r['category'] for t,r,y in rows)),
             complete_objects=sum(sum(t['object']==k for t,r,y in rows)==v for k,v in by.items()),
             stops=dict(Counter(y['stop'] for t,r,y in rows)),
             tokens=sum(y['tokens'] for t,r,y in rows))
        if mode not in ('bare','declarations','frame'):
            require(all(len(v)==2 for v in texts.values()),'Unpaired contract')
            result[mode].update(contracts_paired=len(texts),
                both=sum(a['passed'] and b['passed'] for (a,_),(b,_) in texts.values()),
                identical=sum(a['sha']==b['sha'] for (a,_),(b,_) in texts.values()),
                wrong_policy=sum(r.get('opposite',r['category']=='opposite') for t,r,y in rows))
        if mode in ('library','evidence','meter','free'):
            result[mode]['reference_copy']=sum(r['target'] for t,r,y in rows)
    return result


def tasks(name,runs,check,validate):
    from . import assembly,contracts
    from .review import model
    check_schedule(name,runs)
    if name=='assembly':
        train,test=assembly.data()
        grade=assembly.grade
        if validate:
            require(check==assembly.controls(),'Control changed')
    else:
        train,test=contracts.data(check)
        def grade(y):
            return contracts.grade_v1(check,y)
        if validate:
            require(check==contracts.qualify(),'Selection changed')
    out={}
    for run in runs:
        x=model(run,{name+'-fit.json':train,name+'-test.json':test},
                'module_fit' if name=='assembly' else 'sft')
        if validate:
            require(grade(x['rows'])==run['grade'],'Delivery drift')
        out[run['run']]=per_mode(test['test'],run)
    return out


def language_results(runs,prior,check,validate):
    from . import language
    from .review import model
    train,test=language.data()
    prev={r['run']:r['result'] for r in prior}
    if validate:
        require(language.qualify()==check,'Language controls')
    results={}
    for run in runs:
        key=run['run']
        x=model(run,{'language-fit.json':train,'language-test.json':test},'module_fit')
        cfg=x['plan']
        seed=cfg['seed']
        initial=prev[f'whole-{seed}-priority']
        require(x['weights']==initial['weights'] and cfg['max_tokens']==cfg['short_tokens']==448
                and cfg['lr']==5e-5 and cfg['size']=='15','Budget drift')
        if key==f'lang-{seed}-original':
            require(x['steps']==0 and cfg['adapter']==initial['adapter'],'Changed adapter')
        else:
            require(key==f'lang-{seed}-prose' and 'start' not in cfg and cfg['arm']=='language' and
                    x['labels']==initial['labels'] and x['steps']==initial['steps']==96,'Label dose')
        if validate:
            require(language.grade(x['rows'])==run['grade'],'Language grade changed')
        results[key]=per_mode(test['test'],run)
    require(len(results)==len(runs)==4,'Language runs')
    return results


def novel_results(runs,control,get,validate):
    from . import novel,assembly,language,whole
    from .review import model
    train={'assembly-fit.json':assembly.data()[0],'language-fit.json':language.data()[0],
           'whole-train.json':whole.data()[0]}
    test=novel.data()
    sources={r['run']:r['result'] for key in ('assembly','lang','whole') for r in get(key+'.ndjson.gz')}
    expected=['base']+[f'{arm}-{seed}-{role}' for seed in (712,942) for arm,role in
                       [('whole','priority'),('lang','prose'),('assembly','bare'),('assembly','frame')]]
    require(len(runs)==9 and {r['run'] for r in runs}=={'novel-'+x for x in expected},'Novel panel')
    if validate:
        require(novel.controls()==control,'Different control stream')
    out={}
    for r in runs:
        parent=r['run'][6:]
        cfg=r['result']['plan']
        prior=sources['whole-base' if parent=='base' else parent]
        filename=prior['plan']['train']
        record=model(r,{filename:train[filename],'novel-test.json':test},'module_fit')
        require(cfg.get('adapter')==prior.get('adapter') and record['weights']==prior['weights'] and
                cfg['short_tokens']==cfg['max_tokens']==640 and not record['steps'],'Changed study')
        if validate:
            require(novel.grade(record['rows'])==r['grade'],'Changed score')
        modes={}
        for mode in ['bare','declarations','frame']:
            pairs=defaultdict(list)
            for task,y,z in zip(test['test'],record['rows'],r['grade']['rows'],strict=True):
                require(task['id']==y['id']==z['id'] and pin(y['text'].strip())==z['sha'],'Label order')
                if task['mode']==mode:
                    pairs[task['object']].append(z)
            grades=[row for v in pairs.values() for row in v]
            modes[mode]=dict(n=len(grades),success=sum(v['passed'] for v in grades),
                paired=sum(a['passed'] and b['passed'] for a,b in pairs.values()),
                duplicate=sum(a['sha']==b['sha'] for a,b in pairs.values()),
                by_object={k:sum(x['passed'] for x in v) for k,v in pairs.items()},
                categories=dict(Counter(x['category'] for x in grades)))
        out[r['run']]=modes
    return out

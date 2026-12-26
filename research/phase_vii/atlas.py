"""Observed events and their denominators. Tags are engineering hypotheses."""
import argparse
from collections import Counter,defaultdict
from hashlib import sha256
from math import comb
from pathlib import Path
from statistics import mean
import json,re
from research.phase_vi.assets import documents,pin,registry,require
from research.phase_vi.factory import identity
from research.phase_vi.pipeline import database,write
from research.phase_vi.review import rows

RULES={
 'transaction_ownership':'fifo|outstanding|queue|router|burst|dma|arbit|ownership|merge|retire',
 'timing_state':'serial|frame|cycle|uart|i2c|swd|rffe|timer|clock|pulse|timing|delay|checkpoint',
 'data_path':'width|pack|fir|audio|pixel|stereo|memory|flash|scan|codec|ecc|parity|crc',
 'control_composition':'bridge|x2p|axi|ahb|apb|ingress|capture|channel|interrupt',
 'experimental_design':'witness|stimulus|diagnos|distingu|shortest|test|pattern|switching|detect|prefix',
 'property_checking':'checker|assert|monitor|audit|observer|scoreboard|sva',
 'constraints':'synth|equiv|bitfold|timing|storage|eco_|_eco|sdc',
 'repair':'repair|edit|patch|fault|defect|debug|local|fix',
 'architecture':'skeleton|blank|implement|scaffold|design|from_scratch',
}


def record(stage,doc,hist):
    a=doc.get('audit',{})
    s=doc.get('slot',doc)
    trial=s['trial']
    task=doc['task']['task_id']
    v=hist.get(trial,{})
    require(stage=='phase-vi' or v.get('reward')==a.get('reward') and trial in hist,trial)
    trace=doc.get('trace',[])
    file=doc['task']['deliverable']
    source=pin(doc.get('initial',{}).get(file,''))
    orig=source
    used={source}
    tests=[]
    changed=repeat=read=0
    for e in trace:
        if not e['executed']:
            continue
        action=e['action']
        if action['tool']=='edit':
            source=pin(action['content'])
            repeat+=int(source in used)
            used.add(source)
            changed+=1
        elif action['tool']=='read':
            read+=int(action.get('file')=='spec.md')
        elif action['tool']=='test':
            o=e['observation']
            tests.append((source,o.get('status'),o.get('category')))
    family=v.get('family') or s.get('kind') or task
    origin=v.get('origin') or s.get('origin','unknown')
    activity=v.get('activity') or s.get('goal') or family
    text=' '.join(map(str,[family,task,origin,file,activity])).lower()
    tags=[k for k,p in RULES.items() if re.search(p,text)] or ['unmapped']
    limits=s.get('limits',doc.get('limits'))
    feedback=s.get('feedback',doc.get('feedback',s.get('arm')))
    y=a.get('reward')
    sent=a.get('submitted',False)
    category=a.get('category','unknown')
    stop=a.get('stop','unclassified')
    model=doc.get('model') or doc.get('requested')
    cost=a.get('tokens',a.get('reported_tokens'))
    test_last=any(k==source for k,_,_ in tests)
    fail=[i for i,t in enumerate(tests) if t[1]=='FAIL']
    repair=any(t[1]=='PASS' and t[0]==source and t[0]!=tests[i][0]
               for i in fail for t in tests[i+1:])
    regression=any(t[1]=='PASS' and any(x[1]=='FAIL' and x[0]!=t[0] for x in tests[i+1:])
                   for i,t in enumerate(tests))
    flags=[]
    if y is None:flags.append('null_submitted' if sent else 'no_submission')
    if stop in ('action_limit','request_limit'):flags.append('limit')
    if 'infrastructure' in category or 'infrastructure' in stop:flags.append('environment')
    if sent and not test_last:flags.append('untested_final')
    if any(k==source and stat=='PASS' for k,stat,_ in tests) and y==0:flags.append('public_pass_terminal_fail')
    if repeat:flags.append('repeat_revision')
    if regression:flags.append('public_regression')
    if v and y==1 and v.get('current_reward',y)!=1:flags.append('review_excluded')
    arm=s.get('arm')
    params=dict(stage=stage,task=task,spec=s.get('spec') or pin(doc['initial'].get('spec.md','')),
                initial=orig,model=model,server=a.get('server_models'),feedback=feedback,limits=limits,
                arm=arm,verifier=s.get('verifier'),original=s.get('condition'),bank=s.get('bank'),
                provider=doc.get('provider'))
    return dict(key=stage+'/'+trial,stage=stage,task=task,family=family,origin=origin,
                activity=activity,file=file,model=model,feedback=str(feedback),arm=arm,
                budget=identity(limits),condition=identity(params),config=params,
                lineage=v.get('joint'),domain=v.get('domain',family),role=v.get('role',activity),
                annotation=v.get('capability'),state=v.get('status',v.get('study_role','probe')),
                skills=tags,submitted=int(sent),reward=y,
                current=v.get('current_reward',y),stop=stop,category=category,
                tokens=cost,requests=a.get('requests'),seconds=doc.get('seconds'),
                calls=len(doc.get('calls',doc.get('requests',[])) or []),
                observed=len(trace),delivered=sum(bool(e.get('observation_delivered')) for e in trace),
                first_response=next((trace[i+1]['action'].get('tool','invalid') for i,e in enumerate(trace[:-1])
                if e['executed'] and e.get('observation_delivered') and e['action'].get('tool')=='test' and
                e.get('observation',{}).get('status')=='FAIL'),None),edits=changed,read_spec=bool(read),repeats=repeat,
                tests=len(tests),first=tests[0][1] if tests else None,
                failed_test=bool(fail),retested_change=any(t[0]!=tests[i][0]
                for i in fail for t in tests[i+1:]),repair=bool(y==1 and repair),
                regression=regression,flags=flags,final=source)


def expected_pass(g, k):
    n=len(g)
    good=sum(x['reward']==1 for x in g)
    if n>=k:
        return 1-comb(n-good,k)/comb(n,k)


def stats(group):
    n=len(group)
    pool=defaultdict(list)
    for r in group:pool[r['condition']].append(r)
    enough=[g for g in pool.values() if len(g)>=3]
    y=Counter(x['reward'] for x in group)
    return dict(n=n,conditions=len(pool),repeated3=len(enough),
        mixed3=sum({0,1}<=set(x['reward'] for x in g) for g in enough),
        no_pass3=sum(not any(x['reward']==1 for x in g) for g in enough),
        condition_mean=round(mean(mean(r['reward']==1 for r in g)for g in pool.values()),6),
        pass_at={str(k):dict(eligible=len(est),mean=round(mean(est),6) if est else None)
                 for k in (1,3,5) for est in [[expected_pass(g,k) for g in pool.values() if len(g)>=k]]},
        calls=sum(r['calls'] for r in group),events=sum(r['observed'] for r in group),
        delivered=sum(r['delivered'] for r in group),responses=Counter(r['first_response'] for r in group
                                                                  if r['first_response']),
        seconds=sum(r['seconds'] or 0 for r in group),time_known=sum(r['seconds'] is not None for r in group),
        sent=sum(r['submitted'] for r in group),binary=y[1]+y[0],passed=y[1],failed=y[0],null=y[None],
        observed=sum(bool(r['observed']) for r in group),tests=sum(r['tests'] for r in group),
        tested=sum(bool(r['tests']) for r in group),failed_test=sum(r['failed_test'] for r in group),
        retested_change=sum(r['retested_change'] for r in group),repair=sum(r['repair'] for r in group),
        regression=sum(r['regression'] for r in group),flags=Counter(k for r in group for k in r['flags']),
        categories=Counter(r['category'] for r in group if r['reward']!=1),
        known_tokens=sum(r['tokens'] is not None for r in group),tokens=sum(r['tokens'] or 0 for r in group))


PREVIOUS = '11415e197ac09b0657350839d8022413cb30b8037f1cd8af9d912a3efc95d690'


def build(index,folder,prior):
    require(sha256(prior.read_bytes()).hexdigest()==PREVIOUS, 'Unexpected prior census')
    v={x['trial']:x for x in map(json.loads,prior.open())}
    require(len(v)==13220,'Missing earlier records')
    for x in registry.query(latest=True):
        require(x['trial'] not in v,'Duplicate trial')
        v[x['trial']]=x
    docs=[record(f.parts[1],d,v) for f,_,d in documents(Path('experiments'))]
    with database(index) as db:
        archive={k:(y,sub) for k,y,sub in db.execute('select id,reward,submitted from session')}
    for r in docs:
        require(archive.pop(r['key'])==(r['reward'],r['submitted']),r['key'])
    missing={k.split('/',1)[1] for k in archive}
    require(missing==v.keys()-{x['key'].split('/',1)[1] for x in docs},'Incomplete coverage')
    for key,(value,submitted) in archive.items():
        older=v[key.split('/',1)[1]]
        if key=='pre-send/qwen-ready_withdrawn':
            require(submitted is None and older['category']=='phase_token_reserve','Unexpected pre-send')
            submitted=False
        require(older.get('reward')==value and older.get('submitted')==submitted,key)
        archive[key]=dict(reward=value,submitted=submitted,known='reward' in older,
                          cohort=older['phase'],model=older.get('model'),family=older.get('family'))
    docs.extend(record('phase-vi',d,{}) for d in rows('trials'))
    require(len(docs)==len(set(x['key'] for x in docs)),'Duplicate id')
    write(folder/'untraced.json',archive)
    write(folder/'ledger.json',docs)
    for field in ('stage','family','activity','model','feedback','origin','budget','skills','condition','lineage','domain','role','state','first'):
        groups=defaultdict(list)
        for r in docs:
            for k in (r[field] if field=='skills' else [r[field]]):
                groups[json.dumps([r['stage'],r['model'],k],ensure_ascii=False)].append(r)
        write(folder/(field+'.json'),{k:stats(g) for k,g in groups.items()})
    total=stats(docs)
    write(folder/'totals.json',total)
    write(folder/'history.json',dict(records=len(archive)+len(docs),trace_side=total,
        other=Counter('unknown' if not x['known'] else str(x['reward']) for x in archive.values())))
    write(folder/'catalog.json',dict(capability_patterns=RULES,
        examples={flag:[x['key'] for x in docs if flag in x['flags']] for flag in total['flags']}))
    print(len(archive),len(docs),total['passed'],total['repair'])


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('index',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('prior',type=Path)
    args=cli.parse_args()
    build(args.index,args.out,args.prior)

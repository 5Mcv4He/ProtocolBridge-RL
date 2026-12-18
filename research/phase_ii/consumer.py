"""Read an exported evaluation bundle with just the Python standard library."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def require(check, detail):
    if not check:
        raise ValueError(detail)


def digest(data):
    if isinstance(data,str):
        data=data.encode()
    return hashlib.sha256(data).hexdigest()


def load(root, pin):
    manifest=(root/'manifest.json').read_bytes()
    require(digest(manifest)==pin,'Manifest differs from expected release')
    index=json.loads(manifest)
    require(index['schema']=='bridge-evaluation-1' and
            set(index['files'])=={'tasks.jsonl','records.jsonl','consumer.py'},'Unexpected product')
    for filename,h in index['files'].items():
        require(digest((root/filename).read_bytes())==h, 'Changed '+filename)
    tasks={}
    with (root/'tasks.jsonl').open() as f:
        for line in f:
            t=json.loads(line)
            key=t['condition']
            require(key not in tasks and digest(t['visible']['spec.md'])==t['spec']
                    and digest(t['visible'][t['file']])==t['initial']
                    and set(t['visible'])=={'spec.md',t['file']}, 'Unbound task')
            tasks[key]=t
    seen=set()
    sources={}
    with (root/'records.jsonl').open() as f:
        for line in f:
            r=json.loads(line)
            require(r['trial'] not in seen,'Duplicate trial')
            seen.add(r['trial'])
            t=tasks[r['condition']]
            check(t,r)
            if r['source']:
                require(sources.setdefault(r['source'],t['keep_together'])==t['keep_together'],
                        'Shared submission crosses groups')
            yield t,r
    require(len(seen)==index['records'] and len(tasks)==index['tasks'],'Inventory mismatch')


def check(t,r):
    content=t['visible'][t['file']]
    submitted=False
    tests=[]
    calls=[(i,call['function']['name']) for i,q in enumerate(r['requests'],1)
           for call in q['response']['choices'][0]['message'].get('tool_calls') or ()]
    require(len(r['trace'])<=len(calls) and len(r['requests'])<=r['limits']['requests'],
            'Missing proposals or over budget')
    for i,event in enumerate(r['trace'],1):
        require(event['action_index']==i and not submitted,'After submit or missing action')
        step,tool=calls[i-1]
        require(event['observation_delivered']==(step<len(r['requests'])), 'Delivery mismatch')
        if not event['executed']:
            require(event['observation'].get('status')=='REJECTED','Silent tool failure')
            continue
        a=event['action']
        obs=event['observation']
        require(tool==a['tool'],'Tool drift')
        if a['tool']=='read':
            require(a['file'] in t['visible'] and obs['content']==(
                    content if a['file']==t['file'] else t['visible']['spec.md']), 'Unbound read')
            continue
        if a['tool']=='edit':
            content=a['content']
        elif a['tool']=='test':
            result=r['public'][f'public-{i:02d}']
            require(result['source_sha256']==digest(content) and result['reward']==
                    {'PASS':1,'FAIL':0,'INVALID':None,'ENV_ERROR':None}[obs['status']], 'Public drift')
            tests.append(digest(content))
        else:
            require(a['tool']=='submit','Unexpected tool')
            submitted=True
        require(obs['source_sha256']==digest(content),'Observation drift')
    require(submitted==r['submitted'] and len(tests)<=r['limits']['tests'] and
            len(r['trace'])<=r['limits']['actions'],'Delivery or budget drift')
    if submitted:
        require(r['terminal']['reward']==r['reward'] and
                r['terminal']['source_sha256']==r['source'], 'Wrong grade')
        require(content==r['submission'] and digest(content)==r['source'],'Changed source')
    else:
        require(r['reward'] is None and r['submission'] is None,'Unsubmitted reward')
    require(r['submitted_untested']==(submitted and digest(content) not in tests),'Test mismatch')
    require(sum(q['response']['usage']['total_tokens'] for q in r['requests'])==r['tokens'],
            'Different usage')
    require(not r['candidate'] or (r['reviewed'] and not r['exclude'] and r['reward']==1),
            'Ineligible demonstration')


def view(t,r,kind):
    keys=('trial','condition','provider','model','cohort','arm','limits','feedback','tokens',
          'reward','category','reviewed','submitted','submitted_untested','source','repair',
          'candidate','exclude','usage','receipt')
    base={k:r[k] for k in keys}
    if kind=='tasks':
        return t
    if kind=='solutions':
        return dict(base,file=t['file'],content=r['submission']) if r['candidate'] else None
    if kind=='failures':
        return dict(base,content=r['submission']) if r['reward']!=1 else None
    if kind=='trajectories':
        return r if r['reviewed'] else None
    return base


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--sha256',required=True)
    p.add_argument('--view',choices=('summary','tasks','solutions','failures','trajectories','evaluation'),
                   default='summary')
    p.add_argument('--filter',action='append',default=[],metavar='KEY=JSON_OR_TEXT')
    args=p.parse_args()
    filters={}
    for f in args.filter:
        key,raw=f.split('=',1)
        try:
            value=json.loads(raw)
        except json.JSONDecodeError:
            value=raw
        filters[key]=value
    seen=set()
    counts=defaultdict(Counter)
    for t,r in load(args.root,args.sha256):
        combined={**t,**r,'tests_allowed':r['limits']['tests']}
        if any((v not in combined[k] if isinstance(combined[k],list) else combined[k]!=v)
               for k,v in filters.items()):
            continue
        if args.view=='summary':
            stats=counts[r['cohort']]
            stats['records']+=1
            stats[{None:'null',0:'failure',1:'success'}[r['reward']]]+=1
            for k in ('submitted','submitted_untested','candidate','reviewed','repair','tokens'):
                stats[k]+=r[k]
        elif args.view!='tasks' or t['condition'] not in seen:
            result=view(t,r,args.view)
            if result:
                print(json.dumps(result,ensure_ascii=False))
        seen.add(t['condition'])
    if args.view=='summary':
        print(json.dumps(dict(conditions=len(seen),cohorts=counts),indent=2,sort_keys=True))


if __name__=='__main__':
    main()

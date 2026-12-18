"""Python standard-library reader for public engineering study records."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json


def digest(raw):
    return hashlib.sha256(raw.encode() if isinstance(raw,str) else raw).hexdigest()


def require(test,why):
    if not test:
        raise ValueError(why)


def check(doc,seen):
    a,slot = doc['audit'],doc['slot']
    name = doc['task']['deliverable']
    content = doc['initial'][name]
    limits = slot['limits']
    require(doc['schema'] in ('public-observation-1','public-stop-1') and
            not {'reserved','heldout','reference'} & doc.keys() and
            doc['token_ids'] is doc['exact_weights'] is doc['behavior_probabilities'] is None
            and name==Path(name).name and name not in ('','..','spec.md','.')
            and set(doc['initial'])=={name,'spec.md'}
            and slot['task']==doc['task']['task_id'] and len(doc['seal'])==64
            and digest(content)==slot['initial'] and digest(doc['initial']['spec.md'])==slot['spec'],
            'Wrong contract')
    calls = []
    total = cached = output = 0
    for step,call in enumerate(doc['calls'],1):
        response = call['response']
        require(response['id'] not in seen and response['model']==doc['model']
                and len(call['request'])==64 and call['seconds']>=0,'Duplicated or invalid call')
        seen.add(response['id'])
        message = response['choices'][0]['message']
        require(not message.get('reasoning_content'),'Private content')
        calls.extend((step,proposal['function']) for proposal in message.get('tool_calls') or [])
        usage = response['usage']
        require(usage['total_tokens']==usage['prompt_tokens']+usage['completion_tokens'] and
                0<=usage['prompt_cache_hit_tokens']<=usage['prompt_tokens'],'Bad token count')
        cached += usage['prompt_cache_hit_tokens']
        output += usage['completion_tokens']
        total += usage['total_tokens']
    require(0<len(doc['calls'])==a['requests']<=limits['requests'] and total==a['tokens']
            and len(doc['trace'])==a['actions']<=min(limits['actions'],len(calls)),'Wrong limits')
    submitted = False
    receipts = set()
    tests = 0
    checked = set()
    last_change = None
    delivered = []
    scope = None
    stopped = doc['schema']=='public-stop-1'
    for i,e in enumerate(doc['trace'],1):
        step,proposal = calls[i-1]
        tool = proposal['name']
        z = e['observation']
        require(not submitted and e['action_index']==i and
                e['observation_delivered']==(step<len(doc['calls'])),'Invalid ordering')
        if not e['executed']:
            require(z['status']=='REJECTED','Silent action')
            continue
        action = e['action']
        expected = {k:v for k,v in action.items() if k!='tool'}
        if tool=='edit':
            expected['file'] = name
        require(action['tool']==tool and json.loads(proposal['arguments'])==expected,
                'Wrong tool or different executed arguments')
        if tool=='read':
            file = action['file']
            if file=='scope.json':
                require(slot['feedback']=='read_first_service_edge_v1' and scope is not None
                        and z['content']['source_sha256']==digest(content)
                        and z['content']['test']==scope,'Expired observation')
            else:
                require(file in (name,'spec.md') and z['content']==(
                    content if file==name else doc['initial'][file]),'Wrong read')
            continue
        if tool=='edit':
            if content!=action['content']:
                last_change = (i,step)
            content = action['content']
            scope = None
        elif tool=='test':
            tests += 1
            if z['status']=='ENV_ERROR':
                require(stopped and i==a['actions']==doc['interruption']['action'] and
                        doc['interruption']['stage']=='before_dispatch','Unexplained exception')
            else:
                key = f'public-{i:02d}'
                receipts.add(key)
                r = doc['public'][key]
                require(r['source_sha256']==digest(content) and r['reward']=={
                    'FAIL':0,'INVALID':None,'PASS':1}[z['status']],'Wrong public result')
                checked.add(digest(content))
                if e['observation_delivered']:
                    delivered.append((i,step,z['status'],content==doc.get('submission')))
                if z['status']=='FAIL':
                    scope = i
        else:
            require(tool=='submit','Unknown action')
            submitted = True
        require(z['source_sha256']==digest(content),'Stale observation')
    r = doc['terminal']
    require(tests==a['tests']<=limits['tests'] and receipts==set(doc['public'])
            and len(receipts)==tests-int(stopped)
            and submitted==a['submitted']==('submission' in doc)
            and ((not stopped and a['stop']!='public_infrastructure') or
                 (stopped and a['stop']=='public_infrastructure' and
                  doc['trace'][-1]['observation']['status']=='ENV_ERROR'))
            and r['reward']==a['reward'] and r['category']==a['category'],'Disposition drift')
    if submitted:
        require(not stopped and doc['submission']==content
                and digest(content)==r['source_sha256']==a['source'],'Different submission')
    else:
        require(a['reward'] is a['source'] is None,'Missing submission')
    repair = bool(last_change and submitted and r['reward']==1 and
        any(z=='FAIL' and not same and step<last_change[1] for _,step,z,same in delivered) and
        any(z=='PASS' and same and i>last_change[0] for i,_,z,same in delivered))
    return dict(repair=repair,tokens=total,output=output,cache=cached,submitted=submitted,
                untested=submitted and digest(content) not in checked,interrupted=stopped)


def load(root,pin):
    raw = (root/'manifest.json').read_bytes()
    require(digest(raw)==pin,'Untrusted manifest')
    index = json.loads(raw)
    require(index['schema']=='engineering-observations-1'
            and index['reader']==digest((root/'reader.py').read_bytes()),'Wrong reader')
    table = (root/'study.jsonl').read_bytes()
    require(digest(table)==index['table'],'Data changed')
    seen,trials,identity,overlap = set(),set(),{},{}
    for line in table.splitlines():
        item = json.loads(line)
        row,doc = item['evaluation'],item['record']
        slot = doc['slot']
        require(row['trial'] not in trials and row['trial']==slot['trial']
                and row['task']==slot['task'] and row['condition']==slot['condition']
                and row['model']==doc['model'] and row['reward']==doc['audit']['reward']
                and row['feedback']==slot['feedback'] and row['limits']==slot['limits'],
                'Wrong index')
        trials.add(row['trial'])
        key = (slot['task'],slot['spec'],slot['initial'])
        require(identity.setdefault(slot['condition'],key)==key,'Mixed conditions')
        require(check(doc,seen).items()<=row.items(),'Inconsistent derived data')
        require(row['candidate']==(row['reward']==1 and not row['exclude'] and not row['interrupted']),
                'Ineligible solution')
        for source in (doc['audit']['source'],slot['initial'],slot['spec']):
            if source:
                require(overlap.setdefault(source,row['keep_together'])==row['keep_together'],
                        'Cross-group source')
        yield row,doc
    require(len(identity)==index['conditions'] and len(trials)==index['records']
            and len(seen)==index['requests'],'Inventory drift')


def summary(rows):
    return dict(records=len(rows),conditions=len({r['condition'] for r in rows}),
                groups=len({r['keep_together'] for r in rows}),
                rewards=Counter(str(r['reward']) if r['reward'] is None else str(int(r['reward']))
                                for r in rows),
                **{k:sum(r[k] for r in rows) for k in
                   ('requests','tokens','cache','output','submitted','untested','candidate',
                    'interrupted','repair','reviewed')})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--sha256',required=True)
    parser.add_argument('--view',default='summary',
                        choices=('tasks','solutions','failures','evaluation','trajectories','summary'))
    parser.add_argument('--filter',action='append',default=[])
    args = parser.parse_args()
    records = list(load(args.root,args.sha256))
    for flag in args.filter:
        key,raw = flag.split('=',1)
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw
        require(key in records[0][0] if records else True,'Unknown field')
        records = [(r,d) for r,d in records if r[key]==value]
    if args.view=='summary':
        print(json.dumps(summary([r for r,d in records]),indent=2))
        return
    seen = set()
    for r,d in records:
        entry = r
        if args.view=='tasks':
            if r['condition'] in seen:
                continue
            seen.add(r['condition'])
            entry = dict(condition=r['condition'],initial=d['initial'],task=d['task'],
                         activity=r['activity'],object=r['object'],keep_together=r['keep_together'])
        if args.view in ('solutions','failures'):
            if not (r['candidate'] if args.view=='solutions' else r['reward']!=1):
                continue
            entry = dict(r,submission=d.get('submission'))
        if args.view=='trajectories':
            if not r['reviewed']:
                continue
            entry = dict(evaluation=r,record=d)
        print(json.dumps(entry,ensure_ascii=False))


if __name__=='__main__':
    main()

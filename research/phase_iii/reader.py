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


def probe(doc,action,z,content,count,executed):
    """Check the public request and response boundary. Not an HDL simulation."""
    query = action['file']
    require(doc['slot']['feedback']=='service_boundary_probe'
            and doc['task']['deliverable']=='policy.sv','Probe not available')
    fields = query[6:].split(',') if query[6:] else []
    spec = doc['initial']['spec.md']
    pins = spec.split('Inputs in order: ')[1].splitlines()[0].split()
    outputs = spec.split('Outputs in order: ')[1].splitlines()[0].split()
    valid = len(query)<=144 and len(fields)==len(set(fields)) and set(fields)<=set(pins)
    if not executed:
        reason = ('probe_budget_exhausted' if count>4 else
                  'invalid_fragment' if valid else 'bad_probe')
        require(z==dict(status='REJECTED',reason=reason),'Wrong probe refusal')
        return
    require(valid and count<=4 and set(z)=={'file','content'} and z['file']==query,
            'Invalid probe')
    r = z['content']
    require(set(r)=={'source_sha256','inputs','observed'} and
            r['source_sha256']==digest(content) and
            r['inputs']=={k:int(k in fields) for k in pins} and set(r['observed'])==set(outputs)
            and all(type(x) is int and x in (0,1) for v in ('inputs','observed')
                    for x in r[v].values()),'Probe source, input or output mismatch')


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
    probes = tests = 0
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
        if (tool=='read' and slot['feedback']=='service_boundary_probe' and
                isinstance(e['action'],dict) and set(e['action'])=={'tool','file'} and
                isinstance(e['action']['file'],str) and e['action']['file'].startswith('probe:')):
            require(e['action']['tool']==tool and json.loads(proposal['arguments'])==
                    {'file':e['action']['file']},'Unmatched probe')
            probes += 1
            probe(doc,e['action'],z,content,probes,e['executed'])
            continue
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


def signals(doc):
    """Derive process events solely from visible files, receipts and stop records."""
    s = doc['slot']
    current = digest(doc['initial'][doc['task']['deliverable']])
    revisions = {current}
    edits = restore = same = repeated = denied = invalid = public = 0
    tested = {}
    first_pass = last_pass = None
    final_edit = 0
    last_test = None
    regressed = False
    for e in doc['trace']:
        if not e['executed']:
            denied += 1
            continue
        a = e['action']
        if a['tool']=='edit':
            target = digest(a['content'])
            same += int(target==current)
            if target!=current:
                restore += int(target in revisions)
                edits += 1
                revisions.add(target)
                final_edit = e['action_index']
                current = target
        if a['tool']=='test':
            status = e['observation']['status']
            if status=='ENV_ERROR':
                continue
            public += 1
            repeated += int(current in tested)
            invalid += int(status=='INVALID')
            last_test = e['action_index']
            tested[current] = status
            if status=='PASS':
                first_pass = first_pass or last_test
                last_pass = current
            if status=='FAIL' and last_pass and current!=last_pass:
                regressed = True
    require(len(doc['trace'])==doc['audit']['actions'] and
            public+int(doc['schema']=='public-stop-1')==doc['audit']['tests']
            and all(z['evaluation_role']=='public' for z in doc['public'].values())
            and (not doc['audit']['submitted'] or doc['terminal']['evaluation_role']=='terminal'),
            'Inconsistent checks or roles')
    submit = doc['audit']['submitted']
    reward = doc['terminal']['reward']
    state = ('interrupted' if doc['schema']=='public-stop-1' else
             'unsubmitted' if not submit else
             'success' if reward==1 else 'failure' if reward==0 else 'unjudged_submission')
    return dict(executor=s.get('executor','direct'),disposition=state,
                allowance=s['limits']['tests'],attempted=doc['audit']['tests'],
                public_checks=public,invalid_checks=invalid,repeated_checks=repeated,
                edits=edits,identical_edits=same,restorations=restore,denied=denied,
                first_pass_action=first_pass,pass_then_fail=regressed,
                delivered_public_status=tested.get(current) if submit else None,
                submitted_last_pass=(current==last_pass) if submit and last_pass else None,
                checked_after_change=bool(submit and last_test and last_test>final_edit),
                last_change_action=final_edit or None)


def panels(rows):
    """Work totals are sums across trials. Overlap precludes interpreting them as elapsed time."""
    out = {}
    for group in ['all',*sorted({r['cohort'] for r in rows})]:
        sample = [r for r in rows if group=='all' or r['cohort']==group]
        base = summary(sample)
        elapsed = sum(r['seconds'] for r in sample)
        cost = (base['cache']+50*(base['tokens']-base['cache']-base['output'])+200*base['output'])/25e6
        stats = dict(base,dispositions=Counter(r['disposition'] for r in sample),
                     unique_success_files=len({r['source'] for r in sample if r['candidate']}),
                     grade_seconds=round(sum(r['grade_seconds'] for r in sample),3),
                     session_seconds=round(elapsed,3),scenario_cny=round(cost,6))
        for k in ('edits','identical_edits','restorations','denied','public_checks','invalid_checks',
                  'repeated_checks','pass_then_fail','checked_after_change'):
            stats[k] = sum(r[k] for r in sample)
        for label,count in [('judged',base['candidate']+base['rewards']['0']),
                            ('solution',base['candidate']),('repair',base['repair'])]:
            stats['tokens_per_'+label] = round(base['tokens']/count) if count else None
            stats['session_seconds_per_'+label] = round(elapsed/count,2) if count else None
        out[group] = stats
    return out


def load(root,pin):
    raw = (root/'manifest.json').read_bytes()
    require(digest(raw)==pin,'Untrusted manifest')
    index = json.loads(raw)
    require(index['schema'] in ('engineering-observations-1','engineering-observations-2')
            and index['reader']==digest((root/'reader.py').read_bytes()),'Wrong reader')
    table = (root/'study.jsonl').read_bytes()
    require(digest(table)==index['table'],'Data changed')
    seen,trials,identity,overlap = set(),set(),{},{}
    parents,groups = [],{}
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
        require(row['source']==doc['audit']['source'] and row['arm']==slot['arm']
                and row['origin']==slot['origin'] and row['requests']==len(doc['calls'])
                and row['reviewed']==(not row['interrupted']),'Wrong derived identity')
        if index['schema']=='engineering-observations-2':
            require(signals(doc).items()<=row.items() and
                    (row['interrupted'] or row['public_regression']==row['pass_then_fail']),
                    'Wrong process evidence')
            groups[row['trial']] = row['keep_together']
            for key in ('origin','parent','paired_start'):
                if isinstance(slot.get(key),str):
                    parents.append((row['trial'],slot[key]))
            require(row['category']==doc['terminal']['category'] and
                    row['seconds']==doc['seconds'] and row['spec']==slot['spec'] and
                    row['start']==slot['initial'] and row['cohort'] in index['cohorts'] and
                    abs(row['grade_seconds']-sum(z['seconds'] for z in doc['times'].values()))<1e-5,
                    'Mismatched session or grade time')
        yield row,doc
    for child,parent in parents:
        if parent in groups:
            require(groups[parent]==groups[child],'Detached parent')
    require(len(identity)==index['conditions'] and len(trials)==index['records']
            and len(seen)==index['requests'],'Inventory drift')


def summary(rows):
    return dict(records=len(rows),unique_starts=len({r.get('base_condition',r['condition'])
                for r in rows}),conditions=len({r['condition'] for r in rows}),
                groups=len({r['keep_together'] for r in rows}),
                rewards=Counter(str(r['reward']) if r['reward'] is None else str(int(r['reward']))
                                for r in rows),
                **{k:sum(r[k] for r in rows) for k in
                   ('requests','tokens','cache','output','submitted','untested','candidate',
                    'interrupted','repair','reviewed')})


def select(records,flags):
    fields = {k for r,d in records for k in r}
    for flag in flags:
        key,raw = flag.split('=',1)
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw
        require(key in fields,'Unknown field')
        records = [(r,d) for r,d in records if key in r and r[key]==value]
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--sha256',required=True)
    parser.add_argument('--view',default='summary',
                        choices=('tasks','solutions','failures','evaluation','trajectories','summary','costs'))
    parser.add_argument('--filter',action='append',default=[])
    args = parser.parse_args()
    records = list(load(args.root,args.sha256))
    records = select(records,args.filter)
    if args.view=='costs':
        print(json.dumps(panels([r for r,d in records]),indent=2))
        return
    if args.view=='summary':
        print(json.dumps(summary([r for r,d in records]),indent=2))
        return
    seen = set()
    for r,d in records:
        entry = r
        if args.view=='tasks':
            key = r.get('base_condition',r['condition'])
            if key in seen:
                continue
            seen.add(key)
            entry = dict(condition=key,initial=d['initial'],task=d['task'],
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

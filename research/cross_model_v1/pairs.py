"""Paired outcomes by fixed replicate. Missing, interrupted and null have separate denominators."""
from collections import Counter,defaultdict
from hashlib import sha256
import argparse
import json
from pathlib import Path
from .episode import read,sha
from .campaign import inspect_trial,inventory
from .transport import require,MODELS
from .exchange import analyze


def pair_summary(entries,matrix,records):
    cells = defaultdict(dict)
    totals = {provider:Counter() for provider in MODELS}
    require(set(records)<={s['trial'] for s in matrix},'Trial outside matrix')
    for slot in matrix:
        c,provider = slot['condition'],slot['provider']
        key = (c,slot['repeat'])
        require(provider not in cells[key] and entries[c]['task_id']==slot['task'],'Duplicate or foreign cell')
        r = records.get(slot['trial'])
        totals[provider]['planned']+=1
        value = 'pending'
        if r is not None:
            require(r['task']==slot['task'] and r['provider']==provider and r['trial']==slot['trial'],
                    'Trial identity mismatch')
            value = 'unresolved'
            if r.get('reviewed') is True:
                reward = r['reward']
                require(reward in (0,1,None) and not isinstance(reward,bool),'Invalid outcome')
                value = 'null' if reward is None else ('pass' if reward else 'fail')
                totals[provider]['reviewed']+=1
                if r.get('first_test') is not None:
                    totals[provider]['with_test']+=1
                    totals[provider]['first_pass']+=int(r['first_test']=='PASS')
                if 'test_status' in r:
                    totals[provider]['invalid_tests']+=r['test_status'].count('INVALID')
                if r.get('submitted') is False:
                    totals[provider]['unsubmitted']+=1
                    if r.get('test_status',[])[-1:]==['PASS']:
                        totals[provider]['last_pass_no_submission']+=1
                for k in ('submitted','verified_repair','regression','submitted_untested',
                          'reported_tokens','seconds','requests','tests','actions','rejected',
                          'edits','distinct_edits','api_seconds','prompt_tokens','completion_tokens'):
                    if k in r:
                        totals[provider][k]+=r[k]
        cells[key][provider]=value
        totals[provider][value]+=1
    outcomes = Counter()
    families = defaultdict(Counter)
    by_base = defaultdict(list)
    for (c,_),cell in cells.items():
        a,b = [cell[k] for k in MODELS]
        outcome = a+'/'+b
        outcomes[outcome]+=1
        families[entries[c]['family']][outcome]+=1
        if a in ('pass','fail') and b in ('pass','fail'):
            by_base[entries[c]['base']].append(int(a=='pass')-int(b=='pass'))
    # Give equal weight to each base. Leave-one-base-out is a sensitivity range, not a confidence interval.
    effects = [sum(v)/len(v) for v in by_base.values()]
    n=len(effects)
    loo = [(sum(effects)-x)/(n-1) for x in effects] if n>=2 else []
    for counts in totals.values():
        counts['attempt_directories']=counts['planned']-counts['pending']
        counts['binary']=counts['pass']+counts['fail']
        for field,denominator in (('success_per_attempt','attempt_directories'),('success_per_binary','binary')):
            counts[field]=counts['pass']/counts[denominator] if counts[denominator] else None
    return dict(order=list(MODELS),providers=totals,pairs=outcomes,families=dict(families),
                paired_binary_bases=n,paired_binary_slots=sum(map(len,by_base.values())),
                mean_base_difference=sum(effects)/n if n else None,
                leave_one_base_out=[min(loo),max(loo)] if loo else None)


def collect(registry,root,policy):
    entries,matrix=inventory(registry)
    h=sha(policy)
    policy_data=read(policy)
    require(policy_data['mode']=='paired' and read(root/'policy.json')==policy_data
            and Path(policy_data['root']).resolve()==root.resolve()
            and policy_data['index']==sha(registry/'index.json'),'Changed registry or policy')
    require(all(p.name in {s['trial'] for s in matrix} for p in root.iterdir() if p.is_dir()),
            'Unexpected trial directory')
    results={}
    for slot in matrix:
        trial=slot['trial']
        folder=root/trial
        if folder.exists():
            require(slot['task'] in policy_data['enabled'],'Unplanned task')
        state=inspect_trial(folder,slot,h)
        if state=='pending':
            continue
        if state=='review_required':
            results[trial]=dict(slot,reviewed=False)
            continue
        plan=read(folder/'plan.json')
        row=entries[slot['condition']]
        require(plan['inputs']==row and plan['profile']==read(policy)['bindings'],'Unmatched source')
        item=read(folder/'projection.json')
        require(item['plan']==sha(folder/'plan.json') and item['audit']==read(folder/'result.json'),
                'Unbound projection')
        require(all(sha256(item['initial'][k].encode()).hexdigest()==row[field]
                    for k,field in (('spec.md','spec'),(row['file'],'initial')))
                and plan['budget']==policy_data['providers'][slot['provider']]
                and item['audit']['server_models']==[MODELS[slot['provider']]],'Mismatched profile')
        results[trial]=dict(analyze(item),reviewed=True)
    return dict(summary=pair_summary(entries,matrix,results),results=results,
                remaining=[r['trial'] for r in matrix if r['trial'] not in results])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('registry','root','policy','output'):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    dataset=collect(args.registry,args.root,args.policy)
    with args.output.open('x') as f:
        json.dump(dataset,f,indent=2)

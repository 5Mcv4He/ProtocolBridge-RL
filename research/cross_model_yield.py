"""Training-side delivery and production yield, grouped by engineering task and service."""
import argparse
from collections import Counter,defaultdict

from research.cross_model_checkpoint import HOME,dump,read,sha,RATES
from research.cross_model_lineage import review
from research.cross_model_resource_rows import analyze
from research.cross_model_effort import usage
from research.cross_model_v1.transport import require
from research.cross_model_v1 import exchange

BASE=HOME/'paired-study'


def behavior(row):
    """Require real public feedback and a different final file for a retested repair."""
    info=exchange.analyze(row)
    source=info['source']
    edits=[e for e in row['trace'] if e['executed'] and e['action'].get('tool')=='edit']
    tests=[e for e in row['trace'] if e['executed'] and e['action'].get('tool')=='test']
    delivered=[e for e in tests if e['observation_delivered']]
    passes=[e for e in delivered if e['observation']['status']=='PASS']
    failures=[e for e in delivered if e['observation']['status']=='FAIL']
    match=[e for e in tests if e['observation']['source_sha256']==source]
    after=edits[-1]['action_index'] if edits else 0
    passed_final=any(e['action_index']>after and e['observation']['source_sha256']==source for e in passes)
    repair=info['reward']==1 and passed_final and any(
        f['action_index']<after and f['observation']['source_sha256']!=source for f in failures)
    require(bool(info['verified_repair'])==repair,'Different repair interpretation')
    if not info['submitted']:
        status='unsubmitted'
    elif not match:
        status='untested_file'
    elif passed_final:
        status='retested_pass'
    elif any(t['observation']['status']=='PASS' for t in match):
        status='other_public_pass'
    else:
        status='tested_without_pass'
    recovered=any(p['action_index']<f['action_index']<after for f in failures for p in passes)
    return dict(final_public=status,first=info['first_test'],rejected=info['rejected'],
                tests=len(tests),delivered=len(delivered),edits=len(edits),
                distinct_edits=info['distinct_edits'],regression=info['regression'],
                verified_repair=repair,repair_after_regression=repair and recovered,
                final_previously_passed=repair and any(p['action_index']<after and
                    p['observation']['source_sha256']==source for p in passes),
                seconds=info['seconds'],api_seconds=info['api_seconds'],meter=usage(row['requests']))


def aggregate(rows):
    count=Counter()
    unique=set()
    for r in rows:
        y=r['reward']
        count.update(starts=1,sealed=int(r['audited']),binary=int(y is not None),
                     submitted=int(r['submitted']),reported_tokens=r['tokens'],
                     undiscounted_micro_cny=r['undiscounted_micro_cny'],
                     grade_seconds=r['grade_seconds'],compiles=r['compiles'],simulations=r['simulations'])
        count[{None:'null',0:'fail',1:'pass'}[y]]+=1
        b=r['behavior']
        if b is None:
            require(y is None and not r['submitted'] and not r['audited'],'Interrupted outcome')
            count['interrupted']+=1
            continue
        count.update(tests=b['tests'],delivered=b['delivered'],rejected=b['rejected'],
                     repeated_edit_hashes=b['edits']-b['distinct_edits'],timed_trials=1,
                     measured_seconds=b['seconds'],api_seconds=b['api_seconds'],
                     tested=int(b['first'] is not None),first_test_pass=int(b['first']=='PASS'),
                     regression=int(b['regression']),verified_repair=int(b['verified_repair']),
                     repaired_regression=int(b['repair_after_regression']))
        count[b['final_public']]+=1
        if y==1:
            require(r['submitted'] and r['source'],'Absent successful source')
            unique.add(r['source'])
            count['success_'+b['final_public']]+=1
    count['distinct_correct_files']=len(unique)
    return dict(counts=dict(count),per_correct_delivery={
        k:count[k]/count['pass'] if count['pass'] else None
        for k in ('reported_tokens','grade_seconds','undiscounted_micro_cny')})


def build(n):
    native=read(BASE/f'inventory-{n:04d}.json')
    sources=read(BASE/f'lineage-{n:04d}.json')
    work=read(BASE/f'work-{n:04d}.json')
    require(review(n)==sources and analyze(work,n)==work['summary'],'Changed source')
    rows=[]
    groups=defaultdict(list)
    for item,r in zip(work['rows'],sources['rows'],strict=True):
        trial=r['trial']
        branch=r['branch']
        provider=r['provider']
        path=(BASE if branch=='primary' else BASE/'derived')/'training'/(trial+'.json')
        b=behavior(read(path)) if path.exists() else None
        if b:
            meter=b['meter']
        elif branch=='primary':
            meter=native['results'][trial]['usage']
        else:
            meter=next(x['usage'] for x in read(BASE/'derived/inventory.json')['results'] if x['trial']==trial)
        require(meter['tokens']==r['tokens'],'Token mismatch')
        u,v=RATES[provider]
        grades=list(item['grades'].values())
        out=dict(trial=trial,branch=branch,task=r['task'],provider=provider,keep_together=r['keep_together'],
                 submitted=r.get('submitted',False),reward=r['reward'],source=r.get('final'),tokens=r['tokens'],
                 audited=b is not None,behavior=b,undiscounted_micro_cny=u*meter['prompt']+v*meter['output'],
                 grade_seconds=sum(a['grade_seconds'] for a in grades),compiles=sum(a['compile'] for a in grades),
                 simulations=sum(a['simulation'] for a in grades))
        rows.append(out)
        for label in (branch,branch+'/'+provider,branch+'/'+r['task']):
            groups[label].append(out)
    return dict(schema='paired-production-yield-v1',lineage=sha(BASE/f'lineage-{n:04d}.json'),
                work=sha(BASE/f'work-{n:04d}.json'),groups={k:aggregate(v) for k,v in groups.items()},rows=rows,
                scope='Observed spend across all starts per correct delivery. Missing receipts excluded. '
                      'No pilot, no reserved outcomes. Grade time includes reserved work. No invoice.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('n',type=int)
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    out=BASE/f'yield-{args.n:04d}.json'
    data=build(args.n)
    if args.write:
        dump(out,data)
    require(read(out)==data,'Different production yield')
    print(data['groups']['primary'])

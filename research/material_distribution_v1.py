"""Finite, deterministic production selection using public behavior and gate cost.

No evaluation partition, heldout reward or untested candidate grade is read.
Feature labels guide sampling; they neither prove coverage nor grant admission.
"""
import argparse,hashlib,json,math,statistics
from pathlib import Path
from task_families.material_batch_v1 import validate,semantic_key,producer


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def features(domain,c):
    producer(domain).validate(c)
    if domain=='ahb_to_apb_v1':
        flags={'subword':c['transfer_bytes']==[1,2,4],
               'nonpower_window':bool(c['size']&(c['size']-1)),
               'nonpage_base':bool(c['base']%4096),
               'cross_page':c['base']//4096!=(c['base']+c['size']-1)//4096,
               'upper_half':c['base']>=2**31,
               'exact_top':c['base']+c['size']==2**32}
    else:
        regs=c['registers']
        def bitmask(r):return any(((r['write_mask']>>(8*i))&255) not in (0,255) for i in range(4))
        flags={'ro':any(r['access']=='ro' for r in regs),'w1c':any(r['access']=='w1c' for r in regs),
               'sparse_bitmask':any(bitmask(r) for r in regs),
               'w1c_reserved_bits':any(r['access']=='w1c' and r['reset']&(~r['write_mask']&0xffffffff) for r in regs),
               'upper_half':any(r['address']>=2**31 for r in regs),
               'address_holes':any(b-a>4 for a,b in zip(sorted(r['address'] for r in regs),sorted(r['address'] for r in regs)[1:])),
               'wait':c['wait_cycles']>0}
    names=sorted(n for n,v in flags.items() if v)
    return set(names+['%s&%s'%(a,b) for i,a in enumerate(names) for b in names[i+1:]])


def select(candidates,admissions,behaviors,slots,max_estimated_seconds):
    validate(candidates)
    if admissions.get('schema')!='crossdomain-industrial-admission-results-v1':raise ValueError('Actual instance evidence required')
    if type(slots)!=int or not 2<=slots<=12 or not isinstance(max_estimated_seconds,(int,float)) or not math.isfinite(max_estimated_seconds) or max_estimated_seconds<=0:raise ValueError('Finite bounded selection required')
    domains=sorted({x['domain'] for x in candidates['contracts']});cost={};covered={d:set() for d in domains};failure={d:0 for d in domains};known=set()
    for d in domains:
        rows=[r for r in admissions['records'] if r['domain']==d]
        if not rows or any(r['status']!='source_matched_runnable' or r['execution_seconds']<=0 for r in rows):raise ValueError('Matching measured domain cost required')
        cost[d]=statistics.median(r['execution_seconds'] for r in rows)
        for r in rows:
            covered[d]|=features(d,r['contract']);known.add(semantic_key(d,r['contract']))
    seen_trials=set()
    for b in behaviors:
        if b.get('schema') not in ('audited-material-behavior-v1','audited-material-behavior-v2') or not b['audit']['accepted'] or b['trial_id'] in seen_trials:raise ValueError('Distinct audited public behavior required')
        seen_trials.add(b['trial_id']);d=b['domain']
        if d not in failure:raise ValueError('Unsupported behavior domain')
        tests=b['public_tests']
        if b['final_known_public_failure'] and any(t['source_sha256']==b['final_source_sha256'] and t['verdict']=='FAIL' and t['model_receipt_confirmed'] and t['category'] in ('transaction_functional_error','protocol_timing_error') for t in tests):failure[d]+=1
    candidates_left=list(candidates['contracts']);selected=[];spent=0;counts={d:0 for d in domains}
    # First retain every domain; remaining slots use novelty + observed need per measured cost.
    while len(selected)<slots:
        needed={d for d,n in counts.items() if not n};rank=[]
        for row in candidates_left:
            d=row['domain'];c=row['contract'];key=semantic_key(d,c)
            if key in known or (needed and d not in needed) or spent+cost[d]>max_estimated_seconds:continue
            new=features(d,c)-covered[d];score=(1+len(new)+2*failure[d])/cost[d]
            rank.append((-score,c['task_id'],row,new))
        if not rank:break
        _,_,r,new=min(rank,key=lambda x:(x[0],x[1]));d=r['domain'];c=r['contract']
        selected.append(dict(task_id=c['task_id'],domain=d,semantic_key=semantic_key(d,c),new_feature_labels=sorted(new),observed_persistent_public_failures=failure[d],estimated_gate_seconds=cost[d],score=(1+len(new)+2*failure[d])/cost[d]))
        spent+=cost[d];counts[d]+=1;covered[d]|=features(d,c);known.add(semantic_key(d,c));candidates_left.remove(r)
    return dict(schema='material-distribution-selection-v1',selected=selected,counts=counts,estimated_seconds=spent,requested=slots,complete=len(selected)==slots and all(counts.values()),not_read=['evaluation partitions','heldout outcomes','posthoc candidate measurements'],scope='Exploratory production heuristic, not a difficulty estimator or evidence of adequate interaction coverage.')


def build(policyfile,out):
    policyfile=Path(policyfile);p=json.loads(policyfile.read_text())
    if set(p)!={'schema','selector_sha256','candidates','admissions','behaviors','slots','max_estimated_seconds'} or p['schema']!='material-distribution-policy-v1' or p['selector_sha256']!=sha(__file__):raise ValueError('Exact frozen selection policy required')
    def load(item):
        if set(item)!={'file','sha256'} or sha(item['file'])!=item['sha256']:raise ValueError('Selection source identity differs')
        return json.loads(Path(item['file']).read_text())
    r=select(load(p['candidates']),load(p['admissions']),[load(x) for x in p['behaviors']],p['slots'],p['max_estimated_seconds']);r['policy_sha256']=sha(policyfile);r['selector_sha256']=sha(__file__)
    with Path(out).open('x') as f:json.dump(r,f,indent=2);f.write('\n')
    return r

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('policy');a.add_argument('out');p=a.parse_args();print(json.dumps(build(p.policy,p.out),indent=2))

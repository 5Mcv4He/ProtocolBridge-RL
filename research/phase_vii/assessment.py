"""Reconcile all intervention receipts and distinguish problem difficulty from evidence use."""
import argparse
from collections import Counter, defaultdict
import json
from math import comb
import re

from research.phase_iii.exchange import replay
from research.phase_vi.assets import pin, require
from .archive import load
from .follow import Variant
from .intervention import Probe
from .placement import Layout

PAIRS = [('base','prefix'),('prefix','legend'),('prefix','witness'),('given','prior'),
         ('given','unordered'),('binary_report','binary_tail'),('decimal_head','decimal_tail'),
         ('binary_report','decimal_head'),('binary_tail','decimal_tail'),('raw','table'),
         ('echo_head','echo_tail'),('original','original_metrics'),('infer','lint')]


def compare(a,b):
    require(set(a)==set(b) and a, 'Unpaired experiment')
    up = sum(b[k] and not a[k] for k in a)
    down = sum(a[k] and not b[k] for k in a)
    n = up+down
    p = min(1,2*sum(comb(n,k) for k in range(min(up,down)+1))/2**n)
    return dict(n=len(a), gains=up, losses=down, both=sum(a[k] and b[k] for k in a),
                delta=(up-down)/len(a), descriptive_sign_p=p)


def restore(row):
    cls = {'probes':Probe,'placement':Layout,'repeat':Layout,'ordering':Variant,'follow':Variant}[row['kind']]
    job = cls(**row['job'])
    g = row['gate']
    require(job.name==g['name'] and g['spec']==pin(job.spec()) and g['start']==pin(job.initial())
        and job.parents==g['parents'] and [x[0] for x in g['results']]==[0,1],'Unqualified job')
    base = job if cls==Probe else job.parent()
    for src,p in zip([base.ref]+([base.second] if hasattr(base,'second') else []),job.parents,strict=True):
        require(pin(src)==p['sha'],'Changed source')
    return job


def assignment(doc,job):
    """Offline: did the final vector use the supplied word? This does not reveal private inputs."""
    m = re.search(r'One shortest input word is (\[[0-3, ]+\])',job.spec())
    if not m:
        return {}
    v = json.loads(m[1])
    try:
        word,a,b = json.loads(doc.get('submission',''))
    except (ValueError,TypeError):
        return {}
    if not isinstance(word,list):
        return {}
    return dict(word_used=word==v, equal_outputs=a==b)


def review(rescore=False):
    controls = {r['trial']:r for r in load('gates')}
    vcs = {r['sha']:r for r in load('vcs')}
    fm = {r['trial']:r for r in load('formal')}
    totals, groups = Counter(), defaultdict(Counter)
    first, success = defaultdict(dict),defaultdict(dict)
    individual = []
    for doc in load('agents'):
        row = replay(doc)
        k = row['trial']
        c = controls.pop(k)
        job = restore(c)
        gate = c['gate']
        arm = job.kind
        require(arm==row['arm'] and row['spec']==gate['spec'] and row['initial']==gate['start']
                and row['task']==job.name and row['server_models']==['deepseek-flash'],k)
        if rescore and row['submitted']:
            require(job.grade(doc['submission'])==(row['reward'],row['category'],c['metrics']),k)
        if k in fm:
            rec = fm.pop(k)
            require(rec['source']==row['source'] and rec['reference']==pin(job.parent().ref)
                and rec['timing_complete'] and all(x['rc']==0 for x in rec['tools'].values()),k)
            require((rec['proof']=='pass')==(c['metrics']['proof']=='equivalent'),k)
        base = gate['base']
        require(base not in success[arm], 'Duplicate condition')
        success[arm][base] = row['reward']==1
        first[arm][base] = next((doc['public'][i]['reward']==1 for i in sorted(doc['public'])),False)
        if arm in ('decimal_head','decimal_tail','echo_head','echo_tail'):
            require(any(e['executed'] and e['action'].get('tool')=='read' and
                        e.get('observation_delivered') and e['observation'].get('content')==job.spec()
                        for e in doc['trace']), 'Missing complete report')
        bad = any(vcs.get(x['sha'],{}).get('status')=='compile_error' for x in job.parents)
        stats = Counter(n=1, correct=int(success[arm][base]), failed=int(row['reward']==0),
                        null=int(row['reward'] is None), first_test=int(first[arm][base]),
                        tested=int(bool(row['tests'])), disputed=int(bad),
                        disputed_pass=int(bad and success[arm][base]), **assignment(doc,job))
        for field in ('requests','actions','submitted','tokens','cache_tokens','tests','seconds',
                      'grade_seconds','repair_opportunity_chain','submitted_untested','regression_observed'):
            stats[field] += row[field] or 0
        for call in doc['calls']:
            usage = call['response']['usage']
            stats['input'] += usage['prompt_tokens']
            stats['output'] += usage['completion_tokens']
        require(stats['input']+stats['output']==stats['tokens'], 'Meter drift')
        stats['cold_micro'] = 2*stats['input']+8*stats['output']
        groups[arm].update(stats)
        totals.update(stats)
        individual.append(dict(trial=k,arm=arm,source=gate['family'],base=base,category=row['category'],
                               stop=row['stop'],**stats))
    require(not controls and not fm and len(vcs)==32,'Incomplete audit')
    for r in vcs.values():
        if r['status']=='resolved':
            require(r['fresh']==r['reused']==r['industrial'],'VCS disagreement')
    pairs = {f'{a}/{b}':dict(final=compare(success[a],success[b]),
                                   tested_first=compare(first[a],first[b])) for a,b in PAIRS}
    return dict(all=totals,arms=groups,pairs=pairs),individual


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--rescore', action='store_true')
    cli.add_argument('--rows', action='store_true')
    args = cli.parse_args()
    summary,rows = review(args.rescore)
    print(json.dumps(rows if args.rows else summary,sort_keys=True))

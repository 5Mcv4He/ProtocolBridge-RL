"""Rebuild the prospective panel from five disjoint permutations of the frozen roster."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
from random import Random
from statistics import mean

from research.phase_iv6 import comparison,stability
from research.phase_iv6.coverage import require,read,digest,freeze
from . import suite,suite_gate,history,interruptions,property_review


def blocks(items):
    ordered = list(suite.schedule(items))
    for rep in range(5):
        pending = ordered[rep*len(items):(rep+1)*len(items)]
        for start in range(0,len(pending),12):
            yield f'vstd-{rep+1}-from{start:03}',pending[start:start+12]


def measure(folder,ref,cells,seen,versions):
    docs = list(read(folder/ref['batch']/'records.jsonl'))
    props = [(s,d.get('submission','')) for (i,s),d in zip(cells,docs,strict=True)
             if i.get('bank')=='properties']
    before = len(seen)
    with property_review.review(props):
        rows,totals = interruptions.verify_batch(folder,ref,cells,seen)
    require(len(seen)-before==totals['requests'],'Repeated or missing response')
    for (item,slot),r,d in zip(cells,rows,docs,strict=True):
        t = slot['trial']
        require(t not in versions and suite.panel.compatible(item,r) and
                (r['reviewed'] or r['interrupted']),'Unmatched launch')
        if r['public_gap']:
            require(item.get('bank')=='properties' and r['reward']==0,'Needs discrepancy review')
            r['witness'] = property_review.evidence(slot,d['submission'])
        versions[t] = history.edits(d)
        r.update(panel_key=item['key'],window=ref['batch'],component=item.get('bank','legacy-panel'),
                 treatment=slot.get('arm'),study_role='standard',phase='V',
                 **{k:item[k] for k in ('domain','group','base','capability','engineering_object','quick')})
    return rows,totals


def collect(folder,index,pin,seen,versions):
    require(digest(index)==pin and suite_gate.validate(),'Panel not qualified')
    rows,counts = [],{}
    for (batch,cells),ref in zip(blocks(suite.roster()),read(index),strict=True):
        require(ref['batch']==batch,'Unexpected window')
        group,cost = measure(folder,ref,cells,seen,versions)
        rows.extend(group)
        counts[batch] = cost
    return rows,counts


def sensitivity(rows,key,draws=3000):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r[key]].append(int(r['reward']==1))
    scores = [mean(v) for _,v in sorted(grouped.items())]
    n = len(scores)
    if n<2:
        return None
    rng = Random(42411)
    samples = sorted(sum(rng.choices(scores,k=n))/n for _ in range(draws))
    return dict(groups=n,equal=mean(scores),draws=draws,
                resampling_percentiles=[samples[draws//40],samples[-1-draws//40]],
                leave_one_out=[(sum(scores)-x)/(n-1) for x in (max(scores),min(scores))])


def summarize(rows,items):
    configs = {i['config']:i for i in items}
    require(configs and len(configs)==len(items) and Counter(r['config'] for r in rows)==
            {k:i['standard_repeats'] for k,i in configs.items()},'Incomplete panel')
    scheduled = Counter((s['trial'],i['config']) for i,s in suite.schedule(items))
    require(scheduled == Counter((r['trial'],r['config']) for r in rows),
            'Duplicate, unknown or misassigned launch')
    axes = ['domain','family','engineering_object','group','activity','origin','file','capability','config']
    if all(r.get('joint') for r in rows):
        axes.append('joint')
    return dict(totals=stability.rates(rows),repetitions=stability.repeats(rows),
                by={k:comparison.compare(rows,k) for k in axes},
                uncertainty={k:sensitivity(rows,k) for k in ['family','group','joint'] if k in axes})


def report(rows):
    return dict(standard=summarize(rows,suite.roster()),
                quick=summarize([r for r in rows if r['quick']],suite.roster(True)))


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    for k in ('folder','index','out'):
        p.add_argument(k,type=Path)
    p.add_argument('--sha256',required=True)
    args = p.parse_args()
    records,batches = collect(args.folder,args.index,args.sha256,set(),{})
    summary = report(records)
    args.out.mkdir(parents=True)
    trials = freeze(args.out/'results.jsonl',records)
    print(freeze(args.out/'summary.jsonl',[dict(summary,batches=batches,trials=trials)]))

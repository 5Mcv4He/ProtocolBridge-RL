"""Measure released material production, separately from archived gate execution."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from . import suite
from .exchange import require


def contracts():
    start = perf_counter_ns()
    groups = defaultdict(list)
    configs = sessions = 0
    known = {}
    for item in suite.choices():
        sessions += item['sessions']
        configs += 1
        signature = (item['task'],item['spec'],item['initial'])
        ident = item['base_condition']
        if ident not in known:
            groups[item['profile']].append(item)
            known[ident] = signature
        require(known[ident]==signature,'Nonunique start')
    return dict(sessions=sessions,configs=configs,starts=len(known),
                index_ns=perf_counter_ns()-start),groups


def measure(reverse):
    index,groups = contracts()
    results = []
    with TemporaryDirectory() as tmp:
        for profile,items in list(groups.items())[::(-1 if reverse else 1)]:
            for n,item in enumerate(items[::(-1 if reverse else 1)]):
                root = Path(tmp)/item['base_condition']
                begin = perf_counter_ns()
                _,_,files,_,_ = suite.bind(profile,item['trial'],root)
                generated = perf_counter_ns()
                suite.export(files,root/'public')
                end = perf_counter_ns()
                results.append(dict(profile=profile,start=item['base_condition'],ordinal=n,
                                    material_ns=generated-begin,export_ns=end-generated))
    return dict(index=index,reverse=reverse,items=results)


def control_cost(label):
    rows = [json.loads(s) for s in (suite.receiver.ROOT/(label+'-controls.jsonl')).read_text().splitlines()]
    costs = defaultdict(float)
    for row in rows:
        if label=='shrink':
            seconds = row['seconds']
        else:
            z = row['result']
            seconds = z['compile_s']+z['simulation_s']
        require(seconds>0,'No measurement')
        costs[row['condition']] += seconds
    return dict(rows=len(rows),starts=len(costs),seconds=round(sum(costs.values()),4),
                median_s=round(median(costs.values()),4))


def review(data,index,groups):
    order = [(p,r['base_condition']) for p,items in groups.items() for r in items]
    require([run['reverse'] for run in data]==[False,True],'Missing direction')
    results = []
    for run in data:
        require(all(run['index'][k]==index[k] for k in ('starts','sessions','configs'))
                and run['index']['index_ns']>0,'Index drift')
        costs = defaultdict(list)
        expected = order[::-1] if run['reverse'] else order
        for (p,key),r in zip(expected,run['items'],strict=True):
            require((r['profile'],r['start'],r['ordinal'])==(p,key,len(costs[p])) and
                    min(r['material_ns'],r['export_ns'])>0,'Missing or reordered sample')
            costs[p].append((r['material_ns']+r['export_ns'])/1e6)
        results.append(dict(index_s=round(run['index']['index_ns']/1e9,3),
                            production_ms=round(sum(map(sum,costs.values())),2),
                            profiles={p:dict(n=len(v),first_ms=round(v[0],3),
                                      second_ms=round(v[1],3) if len(v)>1 else None,
                                      later_median_ms=round(median(v[2:]),3) if len(v)>2 else None)
                                      for p,v in costs.items()}))
    return results


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--measure',action='store_true')
    cli.add_argument('--reverse',action='store_true')
    args = cli.parse_args()
    if args.measure:
        print(json.dumps(measure(args.reverse),separators=(',',':')))
    else:
        require(not args.reverse,'Use --reverse only with --measure')
        index,groups = contracts()
        result = {'controls':{k:control_cost(k) for k in ('component','mask','shrink')}}
        for label in ('material','shared'):
            f = suite.receiver.ROOT/(label+'-time.jsonl')
            result[label] = review([json.loads(s) for s in f.read_text().splitlines()],index,groups)
        print(json.dumps(result,indent=2))

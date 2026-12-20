"""Check current finite controls and bind the 24 historical conditions for a separate calibration."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from pathlib import Path
from research.cross_model_v1 import campaign, bindings
from research.phase_ii.intervention import Limits
from .coverage import ROOT, digest, read, require
from .renewal import LEGACY

PIN = '4e86b29adfc5b6782b4c8566941608194b5a31325527c58419ad2e599c0ad157'


def controls():
    path = ROOT/'finite-checks.jsonl'
    require(digest(path)==PIN,'Changed industrial checks')
    registry,_ = campaign.inventory(LEGACY)
    cases = {k:r for k,r in registry.items() if r['kind']=='finite' and not r.get('alias')}
    gates = {r['condition']:r for r in read(ROOT/'bindings.jsonl') if r['scope']=='finite'}
    require(set(gates)==set(cases) and len(cases)==24,'Missing finite task')
    checked = defaultdict(list)
    for r in read(path):
        key = r['config']
        b = gates[key]
        require(b['bound'] and not b['paused'] and r['gate']==cases[key]['gate']==b['version']
                and b['task']==cases[key]['task_id']==r['task'] and digest(r['control'])==r['source'],
                'Control binding drift')
        require(r['wall']>0 and r['logs'] and all(len(x['sha'])==64 for x in r['logs'])
                and r['reward'] in (0,1) and r['reward']==int(r['category']=='pass')
                and 'infrastructure' not in r['category'],'Missing functional evidence')
        if r['task']=='bitfold_cell_budget_v1':
            m = r['measured']
            require(m['functional_checks_passed'] and m['limit']==22 and
                    m['mapped_cell_count']==23-r['reward'] and
                    (r['reward'] or r['reason']=='mapped_cell_budget_exceeded'),'Structural drift')
        checked[key].append(r)
    require(set(checked)==set(cases) and all([r['reward'] for r in g]==[1,0] and
            g[0]['source']!=g[1]['source'] for g in checked.values()),'Incomplete control pair')
    return cases,checked


def compare(pairs):
    path = ROOT/'finite-isolated.jsonl'
    require(digest(path)=='b21cc84a93c5669dbc542ffa9cb74f05a0199daf57d94e68596971957248656c',
            'Isolated rerun changed')
    original = {r['seal']:r for pair in pairs.values() for r in pair}
    attempts = list(read(path))
    groups = Counter()
    for r in attempts:
        first = original.pop(r['baseline'])
        require(r['logs'] and r['wall']>0 and r['seal']!=first['seal'] and
                all(r[k]==first[k] for k in ('task','source','reward','category')),
                'Rerun unbound or result changed')
        groups[r['task']] += 1
    require(len(groups)==4 and set(groups.values())=={2},'Missing either polarity')
    return attempts


def slots(cases):
    # Hold initial material and public test count fixed. New service dates and
    # independent runs are intentionally kept apart from the primary 888.
    ordered = sorted(cases, key=lambda k:cases[k]['task_id'])
    for block,keys in enumerate((ordered,ordered[::-1]),1):
        for k in keys:
            e = cases[k]
            yield dict(trial=f"finite46-{block}-{e['task_id']}",condition=k,task=e['task_id'],
                       initial=e['initial'],spec=e['spec'],verifier=e['verifier'],kind=e['family'],
                       origin=e['start'],arm='A',feedback='category',bank=PIN,
                       limits=asdict(Limits(e['public_tests'],False)))


def bind(cases,s):
    row = cases[s['condition']]
    require(s in slots(cases),'Unrecognized scheduled condition')
    meta,files,grader,replay = bindings.finite_binding(row)
    require(meta['task_id']==s['task'] and all(digest(files[f])==s[k] for f,k in
            [('spec.md','spec'),(meta['deliverable'],'initial')]),'Changed inputs')
    return meta,files,grader,replay


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--list',action='store_true')
    parser.add_argument('--bind',action='store_true')
    args = parser.parse_args()
    cases,pairs = controls()
    records = [r for g in pairs.values() for r in g]
    repeated = compare(pairs)
    for s in slots(cases):
        if args.bind:
            bind(cases,s)
        if args.list:
            print(json.dumps(s))
    print(json.dumps(dict(tasks=len(cases),checks=len(records),isolated_checks=len(repeated),wall=sum(r['wall'] for r in records),
                          logs=Counter(x['stage'] for r in records for x in r['logs']),
                          reused=sum(r['reused'] for r in records))))


if __name__=='__main__':
    main()

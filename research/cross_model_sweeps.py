"""Compare repeated sweeps without letting pilots or supplemental sessions fill main slots."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from research import cross_model_checkpoint as ck, cross_model_checker_report as checker
from research.cross_model_v1.transport import MODELS, require


def distribution(matrix, records):
    groups = defaultdict(list)
    slots = set()
    for s in matrix:
        identity = s['condition'], s['repeat'], s['provider']
        require(identity not in slots and s['provider'] in MODELS, 'Duplicated service slot')
        slots.add(identity)
        groups[s['condition'], s['repeat']].append(s)
    require(set(records) <= {s['trial'] for s in matrix}, 'Record outside the frozen matrix')
    waves = defaultdict(Counter)
    coverage = defaultdict(Counter)
    families = defaultdict(Counter)
    for (condition, repeat), pair in groups.items():
        require({s['provider'] for s in pair} == set(MODELS) and len({s['task'] for s in pair})==1,
                'Unpaired condition')
        observed = [records[s['trial']] for s in pair if s['trial'] in records]
        for s in pair:
            if s['trial'] in records:
                r = records[s['trial']]
                require(all(r[k]==s[k] for k in ('task','condition','trial','provider','repeat'))
                        and type(r['reviewed']) is bool and (r['reward'] is None or
                        (r['reviewed'] and r['submitted'] and r['reward'] in (0,1)
                        and not isinstance(r['reward'],bool))), 'Unmatched record or verdict')
        complete = len(observed)==2
        audited = complete and all(r['reviewed'] for r in observed)
        binary = audited and all(r['reward'] is not None for r in observed)
        counters = dict(planned_pairs=1, positions=len(observed), both_started=int(complete),
                        both_reviewed=int(audited), both_binary=int(binary),
                        one_sided=int(len(observed)==1), no_starts=int(not observed))
        waves[str(repeat)].update(counters)
        coverage[condition].update(counters)
        families[pair[0]['family']].update(counters)
    return dict(by_sweep=dict(waves), by_family=dict(families),
                by_condition={key:dict(Counter(c[key] for c in coverage.values()))
                              for key in ('both_started','both_reviewed','both_binary')})


def report(dest, n):
    prior = ck.HOME/'paired-study'
    first = ck.read(prior/'manifest-0068.json')
    manifest = dest/f'manifest-{n:04d}.json'
    frozen = ck.read(manifest)
    require(n >= 68 and all(frozen['files'].get(k)==v for k,v in first['files'].items()),
            'Changed base prefix')
    idx = ck.verify(dest,n)
    base = checker.inventory(True)
    require(base==ck.read(checker.FINAL), 'Changed supplementary evidence')
    entries,matrix = ck.campaign.inventory(ck.HOME/'registry')
    matrix = [dict(s,family=entries[s['condition']]['family']) for s in matrix]
    rows = idx['results']
    delta = [rows[s['trial']] for s in matrix[68:n]]
    stats = distribution(matrix, rows)
    # Integer histogram keys become strings in JSON. Normalize for replay.
    for field, hist in stats['by_condition'].items():
        stats['by_condition'][field] = {str(k):hist[k] for k in sorted(hist)}
    return dict(schema='paired-sweep-audit-v1', registry=frozen['registry'], manifest=ck.sha(manifest),
                upstream=ck.sha(checker.FINAL), primary=n, outside_checkpoint=len(matrix)-n,
                records=base['records']+len(delta),
                available_tool_trajectories=base['available_tool_trajectories']+sum(r['reviewed'] for r in delta),
                main_outcomes=Counter('interrupted' if not r['reviewed'] else
                                      {0:'fail',1:'pass',None:'null'}[r['reward']] for r in rows.values()),
                **stats)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('n',type=int)
    cli.add_argument('--directory',type=Path,default=ck.HOME/'paired-study')
    cli.add_argument('--write',action='store_true')
    args=cli.parse_args()
    path=args.directory/f'sweeps-{args.n:04d}.json'
    data=report(args.directory,args.n)
    if args.write:
        ck.dump(path,data)
    require(ck.read(path)==data, 'Changed sweep summary')
    print(data['records'],data['available_tool_trajectories'],data['by_condition'])

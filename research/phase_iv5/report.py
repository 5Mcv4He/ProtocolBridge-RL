"""Generate auditable long-form coverage cells. One vote per launch within a cell."""
import argparse
from collections import Counter, defaultdict
from math import comb
from pathlib import Path
from statistics import mean
import json
from .inventory import collect, require, v

VIEWS = {
    'tasks': ('family','base','task','condition','origin','file','verifier','status'),
    'experiments': ('config','provider','model','feedback','runtime','status'),
    'activities': ('domain','activity'), 'requirements': ('base','capability'),
    'complexity': ('capability','complexity'), 'tools': ('role','runtime'),
    'evidence': ('family','base'), 'delivery': ('activity','model'),
    'failure': ('capability','category'), 'repair': ('first','activity'),
    'intervention': ('feedback','base'), 'cost': ('family','model'),
    'usage': ('joint','family','candidate'), 'policies': ('runtime','feedback','arm'),
}


def strata(rows, fields):
    cells = defaultdict(list)
    for row in rows:
        key = tuple(tuple(row[k]) if isinstance(row.get(k), list) else row.get(k)
                    for k in fields)
        cells[key].append(row)
    return cells


def counts(rows):
    def yes(k):
        return sum(r.get(k) is True for r in rows)
    size = len(rows)
    success = sum(r.get('reward')==1 for r in rows)
    fail = sum(r.get('reward')==0 for r in rows)
    unknown = sum('reward' not in r for r in rows)
    judged = success+fail
    tokens = [r['tokens'] for r in rows if r.get('tokens') is not None]
    grades = [r['grade_seconds'] for r in rows if r.get('grade_seconds') is not None]
    return dict(records=size, reviewed=yes('reviewed'), submitted=yes('submitted'),
                submission_known=sum(r.get('submitted') is not None for r in rows),
                success=success, failed=fail, null=size-judged-unknown, unknown=unknown,
                raw_rate=success/size if size and not unknown else None,
                binary_rate=success/judged if judged else None,
                repair=yes('repair'), repair_known=sum(r.get('repair') is not None for r in rows),
                regression=yes('pass_then_fail'), untested=yes('untested'),
                unique_files=len({r.get('source') for r in rows if r.get('source')}),
                tokens=sum(tokens), metered=len(tokens), timed_grades=len(grades),
                grading_seconds=round(sum(grades), 5), candidates=yes('candidate'))


def paired(rows):
    primary = [r for r in rows if r['phase']=='primary']
    def key(r):
        return r['condition'], r['trial'].rsplit('-',1)[-1]
    pairs = defaultdict(dict)
    for r in primary:
        pairs[key(r)][r['provider']] = r
    require(len(primary)==888 and len(pairs)==444, 'Lost pairs')
    output = {}
    for name, group in [('all',primary), ('outside_router_hold',
                         [r for r in primary if r['status']!='paused'])]:
        cells = Counter()
        bases = defaultdict(list)
        for pair in pairs.values():
            d,q = pair['deepseek'],pair['qwen']
            require(d['base']==q['base'] and d['limits']==q['limits'], 'Different pair')
            if name!='all' and d['status']=='paused':
                continue
            x,y = d['reward'],q['reward']
            cells['missing' if None in (x,y) else 'both' if x==y==1 else
                  'neither' if x==y else 'deepseek_only' if x else 'qwen_only'] += 1
            bases[d['base']].append(int(x==1)-int(y==1))
        rates = [mean(g) for g in bases.values()]
        loo = [(sum(rates)-x)/(len(rates)-1) for x in rates]
        output[name] = dict(pairs=cells, bases=len(bases), base_equal_raw_difference=mean(rates),
                            leave_one_base_range=[min(loo),max(loo)],
                            models={k[0]:counts(g) for k,g in strata(group,['provider']).items()})
    return output


def gaps(rows):
    live = [r for r in rows if r['status']=='current']
    for (key,), group in sorted(strata(live,['config']).items()):
        first = group[0]
        z = counts(group)
        n, s = len(group), z['success']
        state = ('only_null' if not (s or z['failed']) else 'all_success' if s==n else
                 'all_failure' if z['failed']==n else 'mixed' if s and z['failed'] else 'partial')
        reason = dict(only_null='inspect_stop',all_success='challenge_or_transfer',
                      all_failure='decompose',mixed='repeat',partial='inspect_missing')[state]
        yield dict(config=key, task=first['task'], family=first['family'], origin=first['origin'],
                   condition=first['condition'], feedback=first['feedback'], limits=first['limits'],
                   state=state, action=reason, small=n<3, trials=[r['trial'] for r in group],
                   stops=[dict(trial=r['trial'], category=r['category'], stop=r['stop'],
                               tests=r['tests'], actions=r['actions'], submitted=r['submitted'])
                          for r in group if r['reward'] is None], **z)


def stability(rows):
    # Within fixed protocol and model only. Missing launches remain non-deliveries.
    for key, group in strata(rows,['phase','config','provider','model']).items():
        if not key[1]:
            continue
        n = len(group)
        s = sum(r['reward']==1 for r in group)
        yield dict(phase=key[0], config=key[1], provider=key[2], model=key[3], launches=n,
                   successes=s, pass_at={k:1-comb(n-s,k)/comb(n,k) for k in (1,2,3,5) if k<=n})


def write(path, rows):
    with path.open('x') as file:
        for r in rows:
            print(json.dumps(r, sort_keys=True, ensure_ascii=False), file=file)


def build(rows, totals, out):
    out.mkdir(parents=True)
    write(out/'trials.jsonl',rows)
    for name, dims in VIEWS.items():
        fields = ('phase',)+dims
        write(out/(name+'.jsonl'),(dict(zip(fields,k),**counts(g))
              for k,g in strata(rows,fields).items()))
    write(out/'stability.jsonl',stability(rows))
    configs = list(gaps(rows))
    write(out/'configs.jsonl',configs)
    missing = [r for r in configs if r['state']=='only_null']
    write(out/'nulls.jsonl',missing)
    require(len(configs)==1471 and len(missing)==29, 'Unexpected coverage')
    summary = dict(stages={k[0]:counts(g) for k,g in strata(rows,['phase']).items()},
                   current=Counter(r['state'] for r in configs),
                   starts=Counter(r['records'] for r in configs),
                   null_stops=Counter(x['stop'] for r in missing for x in r['stops']),
                   provenance={k:totals[k] for k in ('sessions','largest','groups_after','groups_before')},
                   pairs=paired(rows))
    v.save(out/'summary.json',summary)
    v.save(out/'lineage.json',totals)
    return summary


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for k in ('combined','study','released','out'):
        cli.add_argument(k,type=Path)
    cli.add_argument('--exchange',type=Path)
    args = cli.parse_args()
    build(*collect(args.combined,args.study,args.released,args.exchange), args.out)

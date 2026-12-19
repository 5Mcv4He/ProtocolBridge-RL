"""Plan evidence top-ups from joint/trials.jsonl; recommendations never call a provider."""
import argparse
from collections import Counter, defaultdict
import json
from math import ceil
from pathlib import Path

from . import planner,report
from .matched import v,require


def inspect(rows):
    """Partition current observations. Paused or reserved always dominates active."""
    require(len({r['trial'] for r in rows})==len(rows),'Repeated observation')
    states = Counter()
    cells = defaultdict(list)
    for r in rows:
        if r['status'] in ('current','followup','open-study','paused'):
            require(r.get('config') and r.get('joint'),'Missing identity')
            cells[r['config'],r['provider'],r['model']].append(r)
        else:
            states[r['status']] += 1
    hold = {r['task'] for r in rows if r.get('study_role')=='reserved'}
    reserved = {r['joint'] for r in rows if r.get('study_role')=='reserved'}
    result = []
    for (config,provider,model),g in sorted(cells.items()):
        r = g[0]
        require(len({(x['task'],x['joint']) for x in g})==1,'Ambiguous config identity')
        c = report.counts(g)
        flags = planner.diagnose(g)
        if any(x['status']=='paused' or x['task'] in hold for x in g):
            route = 'quarantine'
        elif provider!='deepseek' or model!='deepseek-flash':
            route = 'offline'
        elif 'review_public_gap' in flags or c['unknown'] or c['reviewed']!=len(g):
            route = 'verify'
        elif 'review_null' in flags:
            route = 'review_stop'
        elif (c['metered']!=len(g) or not any(x.get('grade_seconds') for x in g)
              or not all((x.get('seconds') or 0)>0 and (x.get('tokens') or 0)>0 for x in g)):
            route = 'measure_cost'
        elif len(g)>=5 and not c['success']:
            route = 'decompose'
        elif len(g)>=5 and not c['failed']:
            route = 'challenge' if not c['null'] else 'review_stop'
        else:
            route = 'estimate'
        result.append(dict(config=config,provider=provider,model=model,family=r['family'],
                           joint=r['joint'],task=r['task'],route=route,flags=flags,
                           shares_reserve=r['joint'] in reserved,
                           history=[x['trial'] for x in g],stats=c,
                           peak={k:max(x.get(k) or 0 for x in g)
                                 for k in ('tokens','seconds','grade_seconds')}))
    require(sum(states.values())+sum(len(c['history']) for c in result)==len(rows),'Missing launch')
    return dict(noncurrent_records=states,routes=Counter(c['route'] for c in result),cells=result)


def choose(audit,objective,limits,target=5,quota=2,priority=()):
    require(objective in ('benchmark','research','production') and target>0 and quota>0
            and set(limits)=={'tokens','seconds','grade_seconds'} and
            all(0<x<float('inf') for x in limits.values()),'Bad planning limits')
    def rank(cell):
        c = cell['stats']
        if objective=='benchmark':
            score = c['records'],c['null']
        elif objective=='research':
            score = ('mixed' not in cell['flags'],-c['untested'] / c['records'])
        else:
            score = (-c['repair']/max(c['tokens'],1),-c['candidates']/max(c['tokens'],1))
        return cell['family'] not in priority,score,cell['peak']['tokens'],cell['config']

    used = Counter()
    booked = Counter()
    tasks = set()
    picks = []
    skipped = Counter()
    candidates = sorted([c for c in audit['cells'] if c['route']=='estimate'],key=rank)
    # A second selection from one isolation group cannot displace another group's first.
    for level in range(quota):
        for c in candidates:
            if objective=='production' and c['shares_reserve']:
                continue
            tag = c['joint']
            if booked[tag]!=level or c['task'] in tasks:
                continue
            count = target-c['stats']['records']
            if count<=0:
                continue
            estimate = {k:ceil(c['peak'][k]*count) for k in limits}
            if any(used[k]+x>limits[k] for k,x in estimate.items()):
                continue
            used.update(estimate)
            booked[tag] += 1
            tasks.add(c['task'])
            picks.append(dict(config=c['config'],task=c['task'],isolation=tag,
                              family=c['family'],shares_reserve=c['shares_reserve'],
                              prior=c['history'],flags=c['flags'],estimate=estimate,launches=count))
    for c in candidates:
        if objective=='production' and c['shares_reserve']:
            skipped['reserve_group'] += 1
        elif c['stats']['records']>=target:
            skipped['target_reached'] += 1
        elif c['task'] not in tasks:
            skipped['budget' if booked[c['joint']]<quota else 'isolation_quota'] += 1
        elif not any(p['config']==c['config'] for p in picks):
            skipped['same_object'] += 1
    require(sum(skipped.values())+len(picks)==len(candidates),'Lost proposal')
    return dict(objective=objective,target=target,quota=quota,priority=list(priority),limits=limits,
                forecast=dict(used),selected=picks,deferred=skipped,
                starts=sum(x['launches'] for x in picks))


def freeze(file,destination,limits,**options):
    raw = file.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    audit = inspect(rows)
    import hashlib
    package = dict(input_sha256=hashlib.sha256(raw).hexdigest(),methods={
        path.name:v.sha(path) for path in map(Path,(__file__,planner.__file__,report.__file__))},
        routes=audit['routes'],noncurrent_records=audit['noncurrent_records'],
        proposals=[choose(audit,k,limits,**options) for k in ('benchmark','research','production')])
    destination.mkdir(parents=True)
    report.write(destination/'review.jsonl',audit['cells'])
    v.save(destination/'choices.json',package)
    return package


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('trials',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--priority',nargs='*',default=[])
    cli.add_argument('--target',type=int,default=5)
    cli.add_argument('--quota',type=int,default=2)
    for k in ('tokens','seconds','grade_seconds'):
        cli.add_argument('--'+k.replace('_','-'),type=int,required=True)
    args = vars(cli.parse_args())
    limits = {k:args.pop(k) for k in ('tokens','seconds','grade_seconds')}
    package = freeze(args.pop('trials'),args.pop('out'),limits,**args)
    print(package['routes'],{x['objective']:x['starts'] for x in package['proposals']})

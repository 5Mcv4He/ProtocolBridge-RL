"""Read-only cross-check of a rebuilt IV.6 release. No model or EDA calls."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from .coverage import digest, freeze, read, require

LEDGER = '11415e197ac09b0657350839d8022413cb30b8037f1cd8af9d912a3efc95d690'


def tally(rows):
    rewards = Counter(x['reward'] for x in rows)
    submitted = sum(x['submitted'] is True for x in rows)
    require(set(rewards)<={0,1,None} and
            all(type(x['submitted']) is bool and (x['submitted'] or x['reward'] is None)
                and (not x['repair'] or x['reward']==1) for x in rows),'Unbound decision')
    return dict(records=len(rows),reviewed=sum(x['reviewed'] for x in rows),
                submitted=submitted,binary=rewards[0]+rewards[1],success=rewards[1],
                failed=rewards[0],null=rewards[None],unsubmitted=len(rows)-submitted,
                submitted_null=submitted-rewards[0]-rewards[1],repair=sum(x['repair'] for x in rows),
                requests=sum(x['requests'] for x in rows),tokens=sum(x['tokens'] for x in rows))


def grouped(rows, field):
    groups = defaultdict(list)
    for x in rows:
        groups[x[field]].append(x)
    return {key:tally(group) for key,group in groups.items()}


def industrial(rows):
    def stats(group):
        return dict(trials=len(group),artifacts=len({x['source'] for x in group}),
                    tasks=len({x['task'] for x in group}),families=len({x['family'] for x in group}),
                    success=sum(x['reward']==1 for x in group),failed=sum(x['reward']==0 for x in group))
    terminal, spot, either, public = [],[],[],[]
    for r in rows:
        stages = {j['stage'] for j in r['industrial_jobs']}
        if 'live public' in stages:
            public.append(r)
        if 'live terminal' in stages:
            terminal.append(r)
        if stages-{'live public','live terminal'}:
            spot.append(r)
        if stages-{'live public'}:
            require(r['submitted'] and r['source'], 'Missing artifact')
            either.append(r)
    return dict(live_terminal=stats(terminal),supplementary=stats(spot),
                union=stats(either),live_public_trials=len(public))


def shifts(primary, index):
    """Do not pool service eras. Compare the outcome support of fresh reviewed pairs."""
    result = defaultdict(Counter)
    for x in primary:
        if x['paused']:
            require(not x['fresh_trials'],'Suspended task was run')
            continue
        fresh = [index[t] for t in x['fresh_trials']]
        require(all(r['condition']==x['condition'] for r in fresh),'Wrong pairing')
        pair = [r for r in fresh if r['reviewed']]
        require(len(pair)==x['fresh_after_gate']==2,'Incomplete industrial comparison')
        positives = sum(r['reward']==1 for r in pair)
        negatives = sum(r['reward']==0 for r in pair)
        key = 'two_correct' if positives==2 else 'two_failed' if negatives==2 else (
              'mixed' if negatives and positives else 'correct_and_null' if positives else
              'failed_and_null' if negatives else 'only_null')
        result[x['action']][key] += 1
    return result


def eligibility(root, index):
    path = root/'eligibility.jsonl'
    require(digest(path)=='28f29e52baa2d84015047b4ce205def73a002013c25148895774c3c5be3f9646',
            'Changed isolation decisions')
    records = list(read(path))
    require(len(records)==len(index) and {r['trial'] for r in records}==index.keys(),
            'Missing eligibility review')
    candidates = [r for r in records if r['positive_for_review']]
    outside = [r for r in records if r['outside_reserve']]
    require(all(r['positive_for_review'] and not r['shares_reserved_group'] and r['source']
                and index[r['trial']]['reward']==1 for r in outside),'Leakage or bad reward')
    fresh = [r for r in outside if r['phase']=='IV.6']
    return dict(candidates=len(candidates),outside=len(outside),files=len({r['source'] for r in outside}),
                fresh_outside=len(fresh),fresh_files=len({r['source'] for r in fresh}))


def build(root):
    ledger = root/'ledger.jsonl'
    audit = root/'audit'
    report, = read(audit/'report.jsonl')
    require(digest(ledger)==LEDGER==report['ledger'],'Changed release')
    for name,sha in report['outputs'].items():
        folder = audit/'coverage' if name in ('matrices','requirements') else audit
        require(digest(folder/(name+'.jsonl'))==sha,'Changed audit partition')
    rows = list(read(ledger))
    index = {r['trial']:r for r in rows}
    new = [r for r in rows if r['phase']=='IV.6']
    require(len(index)==len(rows)==report['combined']['records'] and
            len(rows)-len(new)==8390, 'Duplicate or omitted trial')
    total = tally(new)
    for sub,observed in [(report['current'],total)]+[
            (report['roles'][k],v) for k,v in grouped(new,'study_role').items()]:
        require(all(sub[k]==v for k,v in observed.items()),'Report accounting drift')
    groups = Counter(x['joint'] for x in rows if x['joint'])
    design = defaultdict(list)
    for x in new:
        if x['study_role']=='role_comparison':
            role = 'monitor' if x['activity'] in ('checker_design','scoreboard') else 'implementation'
            origin = x['origin'] if x['origin'] in ('design','scaffold','compound') else 'single'
            design[role,origin].append(x)
    require(len(design)==8 and all(len(g)==(36 if k=='single' else 18)
            for (_,k),g in design.items()),'Unexpected role or initial design')
    output = sum(x['output'] for x in new)
    cache = sum(x['cache'] for x in new)
    billed_input = total['tokens']-output
    require(0<=cache<=billed_input,'Meter drift')
    population = dict(A=1471,B=741,D_open=976)
    panels = {}
    for name,file in zip(population,('configuration','extension','earlier'),strict=True):
        cells = list(read(audit/(file+'.jsonl')))
        require(len(cells)==len({x['config'] for x in cells})==population[name],'Changed scope')
        sizes = Counter(x.get('reviewed',x['starts']) for x in cells)
        panels[name] = dict(reviewed=sizes,mixed=sum(0<x.get('correct',x.get('success'))<x['binary']
                          for x in cells),zero_binary=sum(not x['binary'] for x in cells),
                          three_binary=sum(x['binary']>=3 for x in cells))
    return dict(ledger=LEDGER,total=total,selection=eligibility(root,index),
                exposure=panels,industrial=industrial(new),
                role_starts={f'{role}/{k}':tally(g) for (role,k),g in design.items()},
                renewed_by_historical_screen=shifts(read(audit/'primary.jsonl'),index),
                linked=sum(groups.values()),groups=len(groups),largest=max(groups.values()),
                models=Counter(r['model'] for r in new),inputs=billed_input,cache_hits=cache,output=output,
                peak_scenario_cny=round((200*billed_input+800*output-196*cache)/1e8,6),
                seconds_sum=round(sum(r['seconds'] for r in new),3),
                by={k:grouped(new,k) for k in ('family','activity','file','feedback','runtime','study_role')})


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('release',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    print(freeze(args.out,[build(args.release)]))

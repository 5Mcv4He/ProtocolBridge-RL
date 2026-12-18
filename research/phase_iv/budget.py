"""Count delivered artifacts by matched start, including all null outcomes."""
from collections import Counter,defaultdict
import argparse
import json
from random import Random
from statistics import mean

from research.phase_iii import reader, exchange
from . import interrupted, audio_suite, scan_suite, pixel_suite, page_suite, atpg_suite, burst_suite
from .audio_suite import require, v

ROOT = audio_suite.audio_wire.ROOT
STUDIES = {'stereo-budget':(audio_suite,48231),'scan-budget':(scan_suite,49532),
           'pixel-budget':(pixel_suite,50137),'page-budget':(page_suite,50781),
           'pin-budget':(atpg_suite,57117),'burst-budget':(burst_suite,65791)}


def order(cohort):
    if cohort=='page-revised':
        from . import page_revision
        yield from page_revision.panel()
        return
    if cohort=='page-path':
        from . import page_path
        yield from page_path.allocation()
        return
    if cohort=='pixel-line':
        from . import line_repair
        yield from line_repair.allocation()
        return
    if cohort=='router-design':
        from . import routes
        yield from routes.allocation(v.read(ROOT/'router-design-gate.json'))
        return
    if cohort.endswith('-local'):
        from . import allocation
        yield from allocation.allocation(cohort.removesuffix('-local'))
        return
    if cohort.endswith('-scope'):
        from . import instruments
        yield from instruments.allocation(cohort.removesuffix('-scope'))
        return
    if cohort.endswith('-repair'):
        from . import rework
        seeds = {'stereo':62289,'scan':62333,'pixel':62390,'page':62522}
        label = cohort.removesuffix('-repair')
        yield from rework.allocation(label+'-budget',v.read(ROOT/(cohort+'-starts.json')),seeds[label])
        return
    suite,seed = STUDIES[cohort]
    pairs = list(zip(suite.allocation(2),suite.allocation(4),strict=True))
    Random(seed).shuffle(pairs)
    for i,pair in enumerate(pairs):
        require(pair[0]['condition']==pair[1]['condition'],'Unpaired condition')
        yield from reversed(pair) if i%2 else pair


def entry(cohort,d):
    if d['schema']=='reservation-stop-1':
        from . import curtail
        z,r = curtail.replay(d,set())
    elif d['schema']=='truncated-call-1':
        from . import truncated
        z,r = truncated.replay(d,set())
    elif d['schema']=='public-stop-1':
        z,r = interrupted.replay(d,set())
    else:
        if 'instrument' in d['slot']:
            from . import bench
            z = bench.replay(d)
        elif d['slot']['kind']=='page_acyclic':
            z = exchange.replay(d)
        elif 'line_study' in d['slot'] or 'parent_study' in d['slot'] or 'localization' in d['slot']:
            from . import episode
            z = episode.replay(d)
        else:
            z = exchange.replay(d)
        r = reader.check(d,set())
    ok = z['reward']==1
    usage = ['interruption'] if r['interrupted'] else ['interaction']
    if ok:
        usage.append('correct_delivery')
    if r['repair']:
        usage.append('retested_repair')
    if z['reward']==0:
        usage.append('confirmed_failure')
    require(r['repair']==bool(ok and z['repair_opportunity_chain']),'Repair drift')
    fields = ('task','condition','feedback','trial','arm','limits','origin','reward','category',
              'source','requests','seconds','grade_seconds','spec','first','after_cap_changes')
    family = z['kind']
    activity = ("pattern_design" if family=="pin_atpg" and z["origin"]=="blank" else
                "pattern_repair" if family=="pin_atpg" else
                'control_repair' if family=='stereo_mailbox' else
                'module_design' if z['origin']=='design' else 'module_repair')
    signals = reader.signals(d)
    if r['interrupted']:
        signals['disposition'] = 'interrupted'
    return dict({k:z[k] for k in fields},**r,**signals,object=z['task'],
                cohort=cohort,family=family,activity=activity,model=d['model'],provider=d['provider'],
                usage=usage,reviewed=not r["interrupted"],candidate=ok,file=d['task']['deliverable'],
                keep_together=family,exclude=[z['category']] if z['reward'] is None else [],
                public_regression=z['regression_observed'],base_condition=z['condition'],
                start=z['initial'],exhausted=z['exhausted'],
                request_seconds=sum(c['seconds'] for c in d['calls']))


def records(cohort):
    f = ROOT/(cohort+'.jsonl')
    meta = v.read(f.with_suffix('.json'))
    plan = meta['plan']
    require(plan['plan_order']==list(order(cohort)) and plan['cohort']==cohort
            and v.sha(f)==meta['records'],'Plan or transcript drift')
    slots = plan['plan_order']
    notice = meta.get('curtailment')
    if notice:
        n = len(slots)-len(notice['unstarted'])
        require(0<n<=len(slots) and n%4==0 and
                notice['reason']=='request_reservations' and
                notice['unstarted']==[s['trial'] for s in slots[n:]] and
                set(notice['interrupted'])<=set(s['trial'] for s in slots[n-4:n]),
                'Invalid stopped wave')
        slots = slots[:n]
    seen = set()
    stopped = []
    with f.open() as fd:
        for slot,line in zip(slots,fd,strict=True):
            d = json.loads(line)
            require(slot==d['slot'],'Arm or order drift')
            if d['schema']=='reservation-stop-1':
                stopped.append(slot['trial'])
            interrupted.check(d,seen)
            yield entry(cohort,d),d
    require(stopped==(notice['interrupted'] if notice else []),'Stop list drift')
    require(len(seen)==meta['requests'],'Wrong request count')


def panel(rows):
    summary = reader.panels(rows)['all']
    for name in ('exhausted','submitted','untested','submitted_last_pass'):
        summary[name] = sum(bool(r[name]) for r in rows)
    summary['first'] = Counter(str(r['first']) for r in rows)
    summary['request_seconds'] = round(sum(r['request_seconds'] for r in rows),3)
    summary['submitted_null'] = sum(r['submitted'] and r['reward'] is None for r in rows)
    return summary


def compare(rows,left='T2',right='T4'):
    blocks = defaultdict(dict)
    for row in rows:
        arms = blocks[row['base_condition']]
        require(row['arm'] not in arms,'Duplicate arm')
        arms[row['arm']] = row
    by_obj = defaultdict(list)
    pairs = Counter()
    for arms in blocks.values():
        require(set(arms)=={left,right},'Incomplete pair')
        first,second = arms[left],arms[right]
        require(first['object']==second['object'],'Cross-task pair')
        by_obj[first['object']].append(int(second['candidate'])-int(first['candidate']))
        pairs[str(first['reward'])+' to '+str(second['reward'])]+=1
    rng = Random(2741)
    effects = [mean(group) for group in by_obj.values()]
    draws = sorted(mean(rng.choices(effects,k=len(effects))) for _ in range(4000))
    return dict(pairs=pairs,contract_count=len(effects),change=round(mean(effects),5),
                within_source_contract_resampling=[round(draws[k],5) for k in (100,3899)])


def result(cohort):
    rows = [r for r,_ in records(cohort)]
    totals = panel(rows)
    cost = v.read(ROOT/(cohort+'.json'))['cost']
    require(cost['tokens']==totals['tokens'] and
            cost['undiscounted_micro_cny']==2*totals['tokens']+6*totals['output']
            and cost['peak_estimate_micro_cny']==round(totals['scenario_cny']*1e6),'Usage drift')
    return dict(total=totals,by_arm={arm:panel([r for r in rows if r['arm']==arm])
                                    for arm in ('T2','T4')},contrast=compare(rows),
                outcomes_by_start={k:Counter(str(r['reward']) for r in rows if r['origin']==k)
                                   for k in sorted({r['origin'] for r in rows})})


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('cohort',choices=list(STUDIES))
    print(json.dumps(result(cli.parse_args().cohort),indent=2,sort_keys=True))

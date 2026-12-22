"""Compare the original engineering flags by identity across three fixed scopes."""
from argparse import ArgumentParser
from collections import Counter
import json

from research.phase_iv6.coverage import require
from . import capture_results,host_results,registry

FLAGS = ('no_matching_observation','verify_current_entry','repetition_gap',
         'limited_base_coverage','no_second_confirmed_group','one_artifact_type_or_unknown')


def flags(raw):
    items = set(raw)
    # In this frozen census build_or_qualify labels the same absent observations.
    # Do not silently discard a new, unrelated qualification flag.
    require(len(items)==len(raw),'Duplicate flag')
    if 'build_or_qualify' in items:
        require('no_matching_observation' in items,'Distinct qualification gap')
        items.remove('build_or_qualify')
    require(items<=set(FLAGS),'Review new gap type')
    return items


def rows():
    prior = capture_results.table('requirements')
    runs = {r['trial']:r for r in registry.query(latest=True)
            if r['study_role'] in ('capture_research','collector_research','host_assertions')}
    seen = set()
    matched = set()
    for base,rx,full in zip(prior,capture_results.table('scope'),host_results.table('scope'),strict=True):
        key = base['id']
        require(key==rx['id']==full['id'] and key not in seen,'Changed denominator')
        seen.add(key)
        for x in (rx,full):
            require(x['original']==base['original'] and x['prior']==sorted(base['remaining']),
                    'Changed predecessor')
            added = x['additions']
            actual = [runs[t] for t in added['trials']]
            require(len(set(added['trials']))==len(actual)==added['rows'] and
                    sum(r['current_reward']==1 for r in actual)==added['correct'] and
                    sum(r['current_reward'] is not None for r in actual)==added['binary'] and
                    x['active']['records']==base['prior_active']['records']+len(actual),
                    'Study membership drift')
        require(set(rx['additions']['trials'])<=set(full['additions']['trials']),'Lost study members')
        matched.update(full['additions']['trials'])
        start = flags(base['original'])
        item = dict(id=key,obligation=base['obligation'],original=sorted(start),
                    additions=full['additions'])
        for k,group in [('frozen',base['remaining']),('receivers',rx['now']),('with_assertions',full['now'])]:
            current = flags(group)
            item[k] = dict(cleared=sorted(start-current),persistent=sorted(start&current),
                           newly_flagged=sorted(current-start),remaining=sorted(current))
        yield item
    require(len(seen)==91 and len(runs)==144,'Incomplete history')
    require(Counter(runs[t]['activity'] for t in runs.keys()-matched)==
            {'debug':18,'completion':18},'Unexpected unmatched activity')


def summarize(data):
    original = Counter(f for r in data for f in r['original'])
    result = dict(requirements=len(data),original=original,
                  matched_trials=len({t for r in data for t in r['additions']['trials']}))
    for k in ('frozen','receivers','with_assertions'):
        groups = [r[k] for r in data]
        counts = {key:Counter(f for g in groups for f in g[key])
                  for key in ('cleared','persistent','newly_flagged','remaining')}
        require(counts['cleared']+counts['persistent']==original and
                counts['persistent']+counts['newly_flagged']==counts['remaining'],'Gap imbalance')
        result[k] = dict(counts,all_original_cleared=sum(not g['persistent'] for g in groups),
                         no_flags=sum(not g['remaining'] for g in groups))
    return result


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--rows',action='store_true')
    items = list(rows())
    if cli.parse_args().rows:
        for item in items:
            print(json.dumps(item,ensure_ascii=False))
    else:
        print(json.dumps(summarize(items),indent=2))

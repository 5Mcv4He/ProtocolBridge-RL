"""One scheduled pair per historical all-null cell. No retry-until-verdict."""
from pathlib import Path
from random import Random
from functools import lru_cache
import json
from research.phase_iv import suite, delivery
from .matched import v, require

MISSING = Path('experiments/phase-iv5/nulls.jsonl')


@lru_cache(None)
def originals():
    tasks = suite.catalog(suite.CURRENT)
    rows = list(map(json.loads,MISSING.read_text().splitlines()))
    require(len(rows)==len({r['config'] for r in rows})==29,'Missing cell')
    selected = {}
    for r in rows:
        k = r['config']
        key = tasks[k]['slots'][0]
        profile,trial = key['profile'],key['trial']
        slot = suite.index(profile)[trial]
        require(slot['limits']==r['limits'] and slot['feedback']==r['feedback']
                and slot['task']==r['task'] and slot['limits']['tests'] in (2,4)
                and r['state']=='only_null' and slot['limits']['actions']==20,'Wrong baseline')
        selected[k] = profile,slot
    return selected


def modified(k,arm):
    p,s = originals()[k]
    tests = s['limits']['tests']
    require(arm in ('original','half'),'Unknown test policy')
    return dict(s,profile=p,reference=k,test_policy=arm,prior_trial=s['trial'],
                trial=f"missing-{arm}-{s['trial']}",
                limits=dict(s['limits'],tests=tests if arm=='original' else tests//2))


def panel():
    rng = Random(4531)
    for k in rng.sample(sorted(originals()),len(originals())):
        for arm in rng.sample(['original','half'],2):
            yield modified(k,arm)


def materialize(s,root,prefix=None):
    require(modified(s['reference'],s['test_policy'])==s,'Unscheduled cell')
    p,old = originals()[s['reference']]
    assets = suite.materialize(p,old['trial'],root,prefix)
    require(delivery.configuration(old,assets[0]['deliverable'])==s['reference'],'Stale input')
    return assets

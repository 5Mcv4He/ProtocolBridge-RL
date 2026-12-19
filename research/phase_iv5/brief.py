"""Separate the untested-revision indicator from the action and test counters."""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from random import Random

from . import consumer,status,progress
from .matched import require,v

POLICIES = ('plain','remaining','checked','both')


@lru_cache(None)
def choose():
    cells = defaultdict(lambda:defaultdict(list))
    groups = defaultdict(list)
    for r,d in consumer.read('workspace',set()):
        s = d['slot']
        groups[s['condition']].append((r,s))
    for group in groups.values():
        require(len(group)==6 and sum(s['limits']['status'] for _,s in group)==3,'Incomplete pilot')
        _,slot = next((r,s) for r,s in group if not s['limits']['status'])
        bucket = (slot['kind'],slot['origin'])
        priority = (-sum(int(r['untested']) for r,_ in group),
                    sum(r['tokens'] for r,_ in group),slot['condition'])
        cells[bucket][slot['task']].append((priority,slot))
    out = []
    for bucket,tasks in sorted(cells.items()):
        _,slot = min(item for group in tasks.values() for item in group)
        out.append(slot)
    require(len(out)==20,'Unbalanced family by start')
    return out


def panel():
    rng = Random(4539)
    items = choose()
    for i in range(3):
        for s in rng.sample(items,len(items)):
            for policy in rng.sample(POLICIES,len(POLICIES)):
                yield dict(s,trial=f"brief-{i}-{s['task']}-{s['origin']}-{policy}",
                           policy=policy,adapter=v.sha(Path(__file__)))


def materialize(s,root,prefix=None):
    require(s['policy'] in POLICIES and s['adapter']==v.sha(Path(__file__)) and
            s['limits']['status'] is False,'Invalid status contrast')
    return status.materialize(s,root,prefix)


def attach(session,slot):
    from research.phase_iii import observe
    observe.attach(session,slot)
    policy = slot['policy']
    require(policy in POLICIES and not session.limits.status,'Feedback crossover')
    base = session.handle
    tested = set()

    def handle(action):
        result = base(action)
        if policy=='plain':
            return result
        if action.get('tool')=='test' and result.get('status') in ('FAIL','PASS','INVALID'):
            tested.add(result['source_sha256'])
        if policy in ('remaining','both'):
            result.update(actions_left=session.max_actions-session.actions,
                          tests_left=session.max_tests-session.tests)
        if policy in ('checked','both'):
            result['current_public_tested'] = v.sha(session.work/session.filename) in tested
        v.save(session.out/'trace.json',session.trace)
        return result
    session.handle = handle


def adapters():
    live,replay = progress.adapters()
    live.attach = replay.attach = attach
    return live,replay

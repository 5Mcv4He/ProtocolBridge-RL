"""Observe tool use and behavioral changes, retaining invalid intermediate versions."""
from collections import Counter,defaultdict
from functools import lru_cache
from statistics import mean

from research.phase_iii import preservation,assignment_guard,service_scope,sideband
from .matched import require
from . import study,report


@lru_cache(maxsize=1024)
def wrong(profile,kind,variant,encoding,text):
    raw = text.encode()
    if (encoding=='S' or profile!='keep-study') and not assignment_guard.allowed(raw):
        return None
    if profile=='keep-study':
        cell = preservation.pair.cells.generate.Cell(kind)
        errors = preservation.study.wrong(cell,encoding,text)
        return None if errors is None else frozenset(errors)
    require(profile in ('scope-study','join-study'),'No enumeration oracle')
    core = service_scope.verify
    try:
        c = (service_scope.contract if profile=='scope-study' else sideband.verify.cat).Contract(kind,variant)
        return frozenset(core.errors(c,raw))
    except core.logic.Invalid:
        return None


def behavior(profile,doc):
    s = doc['slot']
    def lookup(text):
        return wrong(profile,s['kind'],s.get('variant'),s.get('encoding'),text)
    text = doc['initial'][doc['task']['deliverable']]
    enumerate_edits = profile!='pin-study'
    last = lookup(text) if enumerate_edits else None
    if enumerate_edits:
        require(last,'Invalid or vacuous repair')
    stats = Counter(starts=1)
    for evt in doc['trace']:
        a = evt['action']
        f = a.get('file')
        if a.get('tool')=='read' and isinstance(f,str) and (f=='scope.json' or f.startswith('probe:')):
            stats['attempted_views'] += 1
            stats['received_views'] += bool(evt['executed'] and evt['observation_delivered'])
        if not evt['executed'] or a['tool']!='edit' or a['content']==text:
            continue
        text = a['content']
        if not enumerate_edits:
            continue
        now = lookup(text)
        if last is not None and now is not None:
            stats['valid_pairs'] += 1
            stats['removed_rows'] += len(last-now)
            stats['introduced_rows'] += len(now-last)
            stats['fix_and_damage'] += bool(last-now and now-last)
            stats['failure_set_unchanged'] += now==last
            stats['first_resolved'] += bool(last and min(last) not in now)
            stats['first_resolved_and_damage'] += bool(last and min(last) not in now and now-last)
        else:
            stats['uncompared_pairs'] += 1
        last = now
    stats['used_view'] = int(bool(stats['received_views']))
    if 'submission' in doc and enumerate_edits:
        require(doc['submission']==text and doc['terminal']['reward']==(
            None if last is None else int(not last)),'Disputed truth-table grade')
        stats['compared_deliveries'] += 1
    return stats


def analyze(items):
    arms = defaultdict(Counter)
    data = []
    for row,doc in items:
        s = doc['slot']
        name = s['study']
        arms[name,s['feedback']].update(behavior(name,doc))
        data.append(dict(row,study=name,policy=s['feedback']))
    entries = {}
    for (name,),rows in report.strata(data,['study']).items():
        cells = report.strata(rows,['policy'])
        baseline = 'category'
        blocks = report.strata(rows,['condition'])
        require(len(cells)==3 and baseline in {k[0] for k in cells} and len(blocks)==6
                and all(Counter(x['policy'] for x in g)==Counter({k[0]:4 for k in cells})
                        for g in blocks.values()),'Incomplete historical contrast')
        for (policy,),group in cells.items():
            stats = dict(summary=study.describe(group),edits=arms[name,policy])
            if policy!=baseline:
                diff = []
                for g in blocks.values():
                    def wins(p):
                        return sum(x['reward']==1 and x['policy']==p for x in g)
                    diff.append((wins(policy)-wins(baseline))/4)
                leave = [(sum(diff)-x)/5 for x in diff]
                stats.update(change=mean(diff),leave_one_design_out=[min(leave),max(leave)])
            entries.setdefault(name,{})[policy] = stats
    return entries


def paired_history(folder,items):
    """Earlier public releases are immutable. Do not silently pool versions."""
    from .inventory import legacy,sources
    previous = {}
    studies = {}
    for _,doc in items:
        slot = doc['slot']
        previous[slot['reference_trial']] = slot
        studies[slot['reference_trial']] = slot['study']
    require(len(previous)==72 and len(items)==288,'Wrong comparison panel')
    require(Counter(d['slot']['reference_trial'] for _,d in items)==
            Counter({key:4 for key in previous}),'Uneven replication')
    old = []
    for _,doc in legacy.load(folder,sources.PIN):
        key = doc['slot']['trial']
        if key not in previous:
            continue
        ref = previous[key]
        require(all(doc['slot'][k]==ref[k] for k in
                    ('spec','task','initial','feedback','limits','verifier','condition')),
                'Stale prior configuration')
        old.append((studies[key],doc))
    require(len(old)==72 and {d['slot']['trial'] for _,d in old}==set(previous),
            'Missing historical starting points')
    def evaluate(documents):
        comparisons = Counter()
        outcomes = defaultdict(Counter)
        for name,d in documents:
            comparisons.update(behavior(name,d))
            r = d['audit']['reward']
            outcomes[name]['success' if r==1 else 'failure' if r==0 else 'null'] += 1
        return dict(edits=comparisons,counts=dict(outcomes))
    return dict(historical=evaluate(old),
                fresh=evaluate((d['slot']['study'],d) for _,d in items))

"""Read portable Phase IV.5 sessions. Requires a trusted checkout of the evidence."""
import argparse
import json
from pathlib import Path
from . import matched, width, planner, truncated, report
from .matched import v, require
from research.phase_iii import reader

ROOT = width.ROOT
FIRST = ROOT/'matched-r1-review.json'


def schedule(name):
    if name=='pilot':
        return list(matched.panel(name,[0],1,465))
    if name=='matched-r1':
        return list(matched.panel(name,[1,2,4,6],3,461))
    if name=='controller':
        # The original gate included nondeterministic elapsed times. The
        # independently rechecked gate has a separate seal. Do not relabel old runs.
        bank = '5327676c91e40fb7bba96e8c73aec79f457ba468e22eca74977287f55e6c52d8'
        return [dict(s,bank=bank) for s in width.allocate(name,width.STARTS,1,491)]
    if name in ('workspace','reserve'):
        from . import status
        return list(status.panel(name))
    if name=='terms':
        from . import terms
        return list(terms.panel())
    if name=='guide':
        from . import guidance
        return list(guidance.panel())
    if name=='sweep':
        from . import sweep
        return list(sweep.panel())
    if name=='distance':
        from . import distance
        return list(distance.panel())
    if name=='trim':
        from . import trim
        return list(trim.panel())
    if name=='prior':
        from . import revisit_iii
        return list(revisit_iii.panel())
    if name=='brief':
        from . import brief
        return list(brief.panel())
    if name=='timing':
        from . import timing
        return list(timing.panel())
    if name=='missing':
        from . import missing
        return list(missing.panel())
    if name=='repeat':
        from . import refresh
        return list(refresh.panel())
    if name=='trailer':
        from . import trailer
        return list(trailer.panel())
    if name=='progress':
        from . import progress
        return list(progress.panel())
    if name=='cones':
        from . import faults
        return list(faults.panel())
    if name=='patterns':
        from . import diagnosis
        return list(diagnosis.panel())
    if name=='capacity':
        return planner.propose(v.read(FIRST),'research',4,2,11500000)['plan_order']
    raise ValueError('Unknown experiment')


def measure(doc, seen):
    if doc['schema'] in ('truncated-before-test-2','interrupted-pin-map-1'):
        _,r = truncated.replay(doc,seen)
    else:
        r = reader.check(doc,seen)
        r.update(reader.signals(doc),candidate=doc['audit']['reward']==1)
    s,z = doc['slot'],doc['audit']
    checks = [e['observation']['status'] for e in doc['trace']
              if e['executed'] and e['action']['tool']=='test']
    gap = any(item['source_sha256']==z['source'] and item['reward']==1
              for item in doc['public'].values()) and z['reward']==0
    require(z['reward'] in (0,1,None) and doc['provider']=='deepseek'
            and doc['model']=='deepseek-flash' and z['tokens']==r['tokens']
            and z['requests']==len(doc['calls']) and z['tests']==len(checks),'Accounting drift')
    return dict(r, trial=s['trial'], family=s['kind'], task=s['task'], activity=s['origin'],
                condition=s['condition'], limits=s['limits'], reward=z['reward'], stop=z['stop'],
                category=z['category'], requests=z['requests'], source=z['source'],
                seconds=doc['seconds'], grade_seconds=sum(x['seconds'] for x in doc['times'].values()),
                first=next(iter(checks),'NONE'), public_gap=gap, reviewed=not r['interrupted'])


def read(name,seen,root=ROOT):
    record = v.read(root/(name+'.json'))
    file = root/(name+'.jsonl')
    require(v.sha(file)==record['sha256'],'Changed public file')
    slots = schedule(name)
    require(record['schedule']==v.api.digest(slots),'Study order changed')
    with file.open() as stream:
        for slot,line in zip(slots,stream,strict=True):
            doc = json.loads(line)
            require(slot==doc['slot'],'Unexpected start')
            yield measure(doc,seen),doc


def audit(name,root=ROOT):
    seen = set()
    rows = [r for r,d in read(name,seen,root)]
    record = v.read(root/(name+'.json'))
    require(record['requests']==len(seen) and report.counts(rows)==record['counts'],
            'Incomplete campaign')
    if name=='matched-r1':
        full = v.read(root/FIRST.name)
        require(v.api.digest(full)==record['selection_input'],'Changed planning input')
        for r,old in zip(rows,full,strict=True):
            require(r.items() <= old.items(),'Selection evidence mismatch')
    return rows


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('name')
    cli.add_argument('--trial')
    args = cli.parse_args()
    if args.trial:
        item = next(d for r,d in read(args.name,set()) if r['trial']==args.trial)
        print(json.dumps(item))
    else:
        print(json.dumps(report.counts(audit(args.name))))

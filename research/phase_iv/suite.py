"""Operator entry to the Phase IV task, evaluation and agent environments.

Pass only requests produced by the controller to a remote model. Keep
the rest of the session and all project files outside the agent workspace.
"""
from collections import Counter
from functools import lru_cache
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import (budget, audio_gate, scan_gate, pixel_gate, page_gate, atpg_gate, burst_gate,
               rework, episode, bench, boundary)
from .audio_suite import require,v
from research.phase_iii import observe

GATES = {'stereo':(audio_gate,'stereo'),'scan':(scan_gate,'shadow'),
         'pixel':(pixel_gate,'view'),'page':(page_gate,'page'),
         'pin':(atpg_gate,'atpg'),'burst':(burst_gate,'burst')}
PROFILES = tuple(k+'-budget' for k in GATES if k!='burst')+tuple(
    k+'-repair' for k in ('stereo','scan','pixel','page'))+('pin-scope','burst-scope')
ARCHIVE = ('pixel-budget','pixel-repair')
EXTENSIONS = ('stereo-local','scan-local','pixel-local','pixel-revised','pixel-line','page-path','page-revised')
RESEARCH_ONLY = ('page-budget','page-repair')
CURRENT = tuple(k for k in PROFILES+EXTENSIONS if k not in ARCHIVE+RESEARCH_ONLY)
CAPABILITIES = {
    'stereo':('I2S receive','word boundary, mailbox and clear priority','policy.sv'),
    'scan':('JTAG scan','state transitions, serial order and host update conflicts','target.sv'),
    'pixel':('DPI monitor','sampling enable, frame timing and data integrity','target.sv'),
    'page':('ONFI discovery','stream checksum, partial page cancellation and publication','target.sv'),
    'pin':('pin fault simulation','logical response and compact fault detection','patterns.json'),
    'burst':('normalized burst monitor','byte validity, snapshot order and concurrency','target.sv')}


def family(profile):
    require(profile in PROFILES+EXTENSIONS,'Unknown profile')
    return profile.split('-')[0]


@lru_cache(maxsize=6)
def admission(label):
    gate,name = GATES[label]
    record = v.read(budget.ROOT/(name+'.json'))
    checks = gate.audit(record)
    if label=='pin':
        return checks
    stats = list(checks)
    if label=='burst':
        stats.append(gate.coverage(record))
    return stats


@lru_cache(maxsize=11)
def index(profile):
    label = family(profile)
    admission(label)
    if profile in ('pixel-local','pixel-revised'):
        from . import boundary_audit
        boundary_audit.audit(v.read(budget.ROOT/'display-review.json'))
    if profile in ('page-path','page-revised'):
        from . import page_path
        page_path.audit(v.read(budget.ROOT/'page-return-gate.json'))
    slots = {}
    if profile=='page-revised':
        from . import page_revision
        planned = page_revision.allocation()
    else:
        planned = boundary.allocation() if profile=='pixel-revised' else budget.order(profile)
    for s in planned:
        require(s['trial'] not in slots,'Duplicate configuration')
        slots[s['trial']] = s
    return slots


def catalog(profiles=PROFILES):
    groups = {}
    for profile in profiles:
        label = family(profile)
        role,ability,file = CAPABILITIES[label]
        for trial,s in index(profile).items():
            identity = dict(contract=s['task'],spec=s['spec'],initial=s['initial'],file=file,
                            verifier=s['verifier'],limits=s['limits'],feedback=s['feedback'])
            key = v.api.digest(identity)
            entry = groups.setdefault(key,dict(identity,key=key,source=label,role=role,
                      historical_only=profile in ARCHIVE,
                      current=profile in CURRENT,
                      capability=ability,origin=s['origin'],parent=s.get('parent_trial'),slots=[]))
            entry['slots'].append(dict(profile=profile,trial=trial))
    return groups


def counts(rows):
    return dict(sources=len({r['source'] for r in rows}),contracts=len({r['contract'] for r in rows}),
                starts=len({(r['spec'],r['initial'],r['verifier']) for r in rows}),
                artifacts=len({r['initial'] for r in rows}),configurations=len(rows),
                slots=sum(len(r['slots']) for r in rows),by_source=Counter(r['source'] for r in rows))


def materialize(profile,trial,destination,prefix=None):
    label = family(profile)
    slot = index(profile)[trial]
    suite = budget.STUDIES[label+'-budget'][0]
    if profile in ('pixel-local','pixel-revised'):
        suite = boundary
    if profile=='pixel-line':
        from . import line_repair
        suite = line_repair
    if profile=='page-path':
        from . import page_path
        suite = page_path
    if profile=='page-revised':
        from . import page_revision
        suite = page_revision
    make = rework.materialize if profile.endswith('-repair') else suite.materialize
    require(not destination.exists(),'Use a fresh destination')
    return make(slot,destination,prefix)


def evaluate(profile,trial,src,out,prefix=None,*,historical=False):
    """Fresh terminal and held-out evaluations. Only the first is the reward."""
    require(profile not in ARCHIVE or historical,'Display v1 archived. Use pixel-revised')
    require(not out.exists(),'Output already present')
    with TemporaryDirectory() as tmp:
        meta,_,grader,review = materialize(profile,trial,Path(tmp)/'input',prefix)
        out.mkdir()
        candidate = out/meta['deliverable']
        candidate.write_bytes(src.read_bytes())
        h = v.sha(candidate)
        records = {}
        for role in ('terminal','heldout'):
            dest = out/role
            result = grader.grade(candidate,dest,role)
            require(result==review(grader,dest,role,h),'Inconsistent evaluation')
            records[role] = {k:result[k] for k in ('reward','category','source_sha256','evaluation_role')}
        require(v.sha(candidate)==h,'Candidate changed')
        v.save(out/'evaluation.json',records)
        return records


def run(profile,trial,out,send,prefix=None,*,historical=False):
    """send(index, public_request, timeout_seconds) returns a native model reply.
    The caller controls provider authorization, metering and request durability.
    A failed call leaves its request in a non-reusable output directory.
    """
    import time
    require(profile not in ARCHIVE or historical,'Display v1 archived. Use pixel-revised')
    require(not out.exists(),'Refusing to reuse session')
    slot = index(profile)[trial]
    out.mkdir()
    m,files,g,review = materialize(profile,trial,out/'input',prefix)
    v.save(out/'plan.json',dict(slot=slot))
    driver = episode if profile.endswith(('-repair','-local','-line')) else bench if profile.endswith('-scope') else observe
    args = dict(prefix=prefix) if driver==episode else {}

    def callback(i,body,timeout):
        path = out/f'api-{i:02d}.json'
        path.touch(exist_ok=False)
        rec = dict(request=body,started=time.time())
        v.save(path,rec)
        answer = send(i,body,timeout)
        v.save(path,dict(rec,response=answer,ended=time.time()))
        return answer

    def grade(src,dest,role):
        start = time.monotonic()
        result = g.grade(src,dest,role)
        v.save(out/('time-'+dest.name+'.json'),dict(role=role,seconds=time.monotonic()-start))
        return result

    start = time.monotonic()
    driver.run(out,m,files,grade,slot,callback,**args)
    v.save(out/'elapsed.json',dict(seconds=time.monotonic()-start))
    from research.phase_iii import exchange
    export = exchange if driver==observe else driver
    result = export.validate(out,m,files,g,review,slot)
    v.save(out/'result.json',result)
    v.save(out/'completion.json',dict(files=exchange.evidence_files(out)))
    return export.project(out,m,files,g,review)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=['summary','list','start','grade'])
    selection = cli.add_mutually_exclusive_group()
    selection.add_argument('--profile',choices=PROFILES+EXTENSIONS)
    selection.add_argument('--current',action='store_true',help='Query supported open profiles including extensions')
    cli.add_argument('--trial')
    cli.add_argument('--historical',action='store_true',help='Explicit replay of superseded grading')
    cli.add_argument('--src',type=Path)
    cli.add_argument('--out',type=Path)
    cli.add_argument('--prefix',type=Path)
    args = cli.parse_args()
    if args.action in ('summary','list'):
        profiles = [args.profile] if args.profile else CURRENT if args.current else PROFILES
        rows = list(catalog(profiles).values())
        if args.action=='list':
            for row in rows:
                print(json.dumps(row))
        else:
            print(json.dumps(counts(rows)))
        return
    require(args.profile and args.out and args.trial,'Specify profile, trial and output')
    if args.action=='start':
        meta,files,_,_ = materialize(args.profile,args.trial,args.out,args.prefix)
        print(json.dumps(dict(task=meta['task_id'],visible=list(files))))
    else:
        require(args.src and args.src.is_file(),'Artifact required')
        print(json.dumps(evaluate(args.profile,args.trial,args.src,args.out,args.prefix,historical=args.historical)))


if __name__=='__main__':
    main()

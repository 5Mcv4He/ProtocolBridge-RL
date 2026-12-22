"""Audit bounded checks by case, including failed invocations and deeper follow-ups."""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import replace
from . import latch_probe
from pathlib import Path

from research.phase_iv6.coverage import read, freeze, require
from . import symbolic_run as run, symbolic_replay as replay
from .channel_change import TRIAL
from .symbolic import fingerprint, panel, DEPTH


LIMITS = {'extended':180,'burst':360}


def plans():
    cases = list(panel())
    require(len({r.key for r in cases})==len(cases),'Repeated case')
    yield 'base',cases,DEPTH,5,False
    yield 'registers',[x for x in cases if x.bank=='paths'],DEPTH,2,True
    yield 'audio',[x for x in cases if x.task.family=='stereo_mailbox'],36,1,False
    yield 'display',[x for x in cases if x.task.family=='display_monitor'],20,1,False
    for depth in range(13,18):
        yield f'first{depth}',[x for x in cases if x.key==TRIAL],depth,1,False


    by_id = {x.key:x for x in cases}
    last = by_id['vstd-4-v-f0b09e7e70c798']
    yield 'extended',[by_id[last.task.name+'_alternate'],last],DEPTH,1,False
    src = by_id[latch_probe.TRIALS[0]]
    fixed = replace(src,key='defaults',text=latch_probe.edited(src.text),label='edited')
    yield 'defaults',[fixed],DEPTH,1,False
    yield 'burst',[last],DEPTH,1,False


def validate_batch(records,cases,depth,reg):
    """A failed multi-case call must be followed by both halves, in order."""
    record = next(records)
    script = ''.join(f'log MARK-{i}\n'+run.flow(f'case{i}',depth,reg) for i in range(len(cases)))
    require(record['script']==fingerprint(script) and record['depth']==depth and
            record['members']==[x.key for x in cases] and record['elapsed']>0 and
            len(record['log'])==64,'Changed comparison call')
    if record['exit']!=0 and len(cases)>1:
        require('results' not in record,'Unexpected partial result')
        half = len(cases)//2
        yield from validate_batch(records,cases[:half],depth,reg)
        yield from validate_batch(records,cases[half:],depth,reg)
        return
    for x,r in zip(cases,record['results'],strict=True):
        require(x.identity().items()<=r.items() and fingerprint(x.miter())==r['miter'],'Mismatched case')
        status = r['status']
        if record['exit']==0:
            require(status in ('bounded_match','witness','inconclusive'),'Unverified SAT result')
        else:
            require(status==('timeout' if record['exit'] is None else 'tool_error'),'Unverified failure')
        if status=='witness':
            require(len(r['inputs'])==depth and r['indices'] and
                    all(type(i) is int and 0<=i<depth for i in r['indices']) and
                    sorted(set(r['indices']))==r['indices'],'Wrong witness depth')
        else:
            require('inputs' not in r and 'indices' not in r,'Unexpected witness')
        yield x,r


def bundle(root):
    for tag,jobs,depth,size,reg in plans():
        path = root/tag
        manifest, = read(path/'manifest.jsonl')
        require(manifest==dict(version=manifest['version'],depth=depth,size=size,
                script=fingerprint(run.flow('case0',depth,reg)),cases=[x.identity() for x in jobs],
                **(dict(wall=LIMITS[tag]) if tag in LIMITS else {})),
                'Unexpected job list')
        starts = range(0,len(jobs),size)
        files = sorted(path.glob('batch-*.jsonl'))
        require([f.name for f in files]==[f'batch-{i:04d}.jsonl' for i in starts],'Missing batch')
        for f in files:
            yield dict(profile=tag,version=manifest['version'],calls=list(read(f)))


def checked(batches,prefix):
    it = iter(batches)
    for tag,jobs,depth,size,reg in plans():
        counts = Counter()
        seconds = 0
        calls = 0
        versions = set()
        disagreements = []
        for start in range(0,len(jobs),size):
            batch = next(it)
            require(batch['profile']==tag,'Wrong study stratum')
            versions.add(batch['version'])
            records = iter(batch['calls'])
            calls += len(batch['calls'])
            seconds += sum(r['elapsed'] for r in batch['calls'])
            for case,r in validate_batch(records,jobs[start:start+size],depth,reg):
                m = replay.findings(case,r,prefix)
                counts[(case.label,case.prior,r['status'])] += 1
                if r['status']=='witness':
                    require(m['replay']['status']=='counterexample','Witness not reproduced')
                    if not m['same_first']:
                        disagreements.append(case.key)
                    yield dict(profile=tag,key=case.key,first=r['indices'][0],
                               same_first=m['same_first'],replay=m['replay'])
            require(next(records,None) is None,'Extra invocation')
        require(len(versions)==1,'Tool version drift')
        yield dict(profile=tag,tool=versions.pop(),cases=len(jobs),depth=depth,calls=calls,
                   seconds=round(seconds,4),different_first=disagreements,
                   outcomes=[dict(role=k,prior=p,status=s,count=n) for (k,p,s),n in sorted(counts.items())])
    require(next(it,None) is None,'Unexpected batch')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest='mode',required=True)
    start = cmd.add_parser('run')
    start.add_argument('tool',type=Path)
    start.add_argument('root',type=Path)
    start.add_argument('--profile')
    collect = cmd.add_parser('collect')
    collect.add_argument('root',type=Path)
    check = cmd.add_parser('replay')
    check.add_argument('results',type=Path)
    for c in (collect,check):
        c.add_argument('out',type=Path)
        c.add_argument('--prefix',type=Path,required=True)
    a = cli.parse_args()
    if a.mode=='run':
        queue = [p for p in plans() if not a.profile or p[0]==a.profile]
        require(queue,'Unknown profile')
        for tag,cases,depth,size,reg in queue:
            run.batches(a.tool,a.root/tag,cases,depth,size,reg,LIMITS.get(tag))
    else:
        data = list(bundle(a.root) if a.mode=='collect' else read(a.results))
        rows = list(checked(data,a.prefix))
        a.out.mkdir(parents=True)
        if a.mode=='collect':
            print(freeze(a.out/'calls.jsonl',data))
        print(freeze(a.out/'replay.jsonl',(r for r in rows if 'key' in r)))
        print(freeze(a.out/'profiles.jsonl',(r for r in rows if 'cases' in r)))

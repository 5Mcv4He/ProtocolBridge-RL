"""Cross-check every reachable joint control transition and both diagnostic budgets."""
from collections import deque
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import require
from task_families.stream_ownership.fixture import Grade,bench,design,fingerprint,simulate,observation


def transitions(family):
    start = design.initial(family)
    paths = {start:()}
    queue = deque([start])
    while queue:
        state = queue.popleft()
        for row in design.alphabet(family):
            ns,_,_ = design.cycle(family,state,row)
            path = paths[state]+(row,)
            if ns not in paths:
                paths[ns] = path
                queue.append(ns)
            yield path


def examples():
    for job in design.objects():
        best,n = design.shortest(job.family,job.distance)
        traces = list(transitions(job.family)) if job.distance==1 else []
        traces.append(best)
        mat,src = bench(job,traces)
        info = dict(task=job.name,control='isolation',spec=fingerprint(job.spec()),
                    search_states=n,transitions=len(traces)-1,length=mat[2],cycles=len(best),
                    bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),source=fingerprint(src),
                    expect=dict(status='pass',observations=mat[2]))
        yield info,mat,src


def run(prefix):
    for info,mat,src in examples():
        yield dict(info,**simulate(mat,src,prefix))


def controls(job):
    seq,_ = design.shortest(job.family,job.distance)
    target = design.signatures(job.family,seq)
    yield 'valid',seq,target,1
    yield 'swapped',seq,[target[1],target[0],*target[2:]],0
    yield 'short',seq[:-1],design.signatures(job.family,seq[:-1]),0
    yield 'too_long',seq+seq,[x+x for x in target],None
    yield 'bad_type',[(False,*seq[0][1:]),*seq[1:]],target,None
    # Independent legal encoding: change a don't-care pin during the test.
    for t,row in enumerate(seq):
        for replacement in design.alphabet(job.family):
            changed = seq[:t]+(replacement,)+seq[t+1:]
            if row!=replacement and design.signatures(job.family,changed)==target:
                yield 'alternative',changed,target,1
                return
    raise ValueError('No equivalent stimulus found')


def check(prefix):
    with TemporaryDirectory() as tmp:
        for job in design.objects():
            path = Path(tmp)/'stimulus.json'
            for name,seq,labels,expect in controls(job):
                path.write_text(json.dumps([seq,labels]))
                r = Grade(job,prefix).evaluate(path,'terminal')
                require(r['reward']==expect,'Wrong control classification')
                if name in ('swapped','short'):
                    require(r['coverage']==dict(predicted=name=='short',separated=name=='swapped'),
                            'Unrelated fault')
                yield dict(task=job.name,control=name,reward=expect,source=r['source_sha256'],
                           category=r['category'],coverage=r.get('coverage'))


def audit(opened,industrial,prefix=None,replay=False):
    from research.phase_iv6.coverage import read
    for (info,mat,src),a,b in zip(examples(),read(opened),read(industrial),strict=True):
        for r in (a,b):
            require(info.items()<=r.items() and observation(r)==info['expect'],'Changed controls')
        require(b['compile_exit']==b['run_exit']==0,'Incomplete industrial checks')
        if replay:
            simulate(mat,src,prefix)

"""Qualify the stimulus generator, including deliberate partial solutions."""
from research.phase_ii.audit import require,fingerprint
from research.phase_ii import challenge
from research.phase_iv6.coverage import read
from task_families.interrupt_diagnosis.verify import Grade,design,bench,expand
from .coverage_gate import verify


def examples():
    for job in design.objects():
        for k in design.LEGAL+design.FAULTS:
            src = job.source(k)
            seq = design.parse(job,src.encode())
            covered = design.complete(job,seq)
            require(covered==(k in design.LEGAL),'Uninformative stimulus')
            m,rtl = bench(job,expand(seq))
            # Judge acceptance a second way using only the packed IRQ pins.
            sig = list(zip(*(r[-17::4] for r in m[1].splitlines()[1:]),strict=True))
            require(all(sig[i]!=sig[j] for i,j in job.pairs)==covered,'Wrong pin projection')
            yield dict(task=job.name,control=k,spec=fingerprint(job.spec()),stimulus=fingerprint(src),
                       source=fingerprint(rtl),bench=fingerprint(m[0]),vectors=fingerprint(m[1]),
                       length=m[2],covered=covered),m,rtl


def grouped():
    for p in design.device.objects():
        if p.observer:
            continue
        jobs = {j.name:j for j in design.objects() if j.target==p}
        if not jobs:
            continue
        members,rows,sources,expected = [],[],set(),[]
        for info,m,src in examples():
            if info['task'] not in jobs:
                continue
            job = jobs[info['task']]
            members.append(info)
            rows.extend(expand(design.parse(job,job.source(info['control']).encode())))
            expected.append(m[1])
            sources.add(src)
        mat,rtl = bench(job,rows)
        require(''.join(expected)==mat[1] and sources=={rtl},'Changed controls')
        yield dict(task=p.name,control='joined',length=len(rows),members=members,
                   source=fingerprint(rtl),bench=fingerprint(mat[0]),vectors=fingerprint(mat[1])),mat,rtl


def run(prefix):
    for info,m,rtl in examples():
        result = challenge.simulate(prefix,m,rtl)
        verify(info,result)
        yield dict(info,**result)


def audit(opened,industrial,prefix=None,replay=False):
    todo = {}
    for (i,m,src),r in zip(examples(),read(opened),strict=True):
        require(i.items()<=r.items(),'Wrong open receipt')
        verify(i,r)
        todo[i['task'],i['control']] = i
        if replay:
            verify(i,challenge.simulate(prefix,m,src))
    for (i,m,src),r in zip(grouped(),read(industrial),strict=True):
        require(i.items()<=r.items() and all(r[k+'_exit']==0 and r[k+'_seconds']>0 and
                len(r[k+'_sha256'])==64 for k in ('compile','run')),'Wrong industrial receipt')
        verify(i,r)
        for u in i['members']:
            require(todo.pop((u['task'],u['control']))==u,'Wrong waveform')
    require(not todo,'Missing industrial controls')

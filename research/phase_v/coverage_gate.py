"""Replay directed and deliberately incomplete stimulus on the entire neighborhood."""
from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import read
from task_families.frame_coverage.verify import Grade,design,bench


def examples():
    for job in design.objects():
        for k in design.LEGAL+design.FAULTS:
            text = job.source(k)
            seq = list(design.expand(job,design.parse(job,text.encode())))
            proof = design.classify(job,seq)
            require(proof['covered']==(k in design.LEGAL),'Wrong coverage judgment')
            mat,rtl = bench(job,seq)
            info = dict(task=job.name,control=k,spec=fingerprint(job.spec()),stimulus=fingerprint(text),
                        source=fingerprint(rtl),bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),
                        length=len(seq),coverage=proof)
            yield info,mat,rtl


def verify(info,result):
    require(observation(result)==dict(status='pass',observations=info['length']),
            'Device and predicted traces disagree')


def run(prefix):
    for info,mat,rtl in examples():
        result = challenge.simulate(prefix,mat,rtl)
        verify(info,result)
        yield dict(info,**result)


def grouped():
    from itertools import groupby
    for name,it in groupby(examples(),lambda x:x[0]['task']):
        rows = list(it)
        job, = (j for j in design.objects() if j.name==name)
        seq = []
        for info,m,src in rows:
            text = job.source(info['control'])
            seq.extend(design.expand(job,design.parse(job,text.encode())))
        mat,rtl = bench(job,seq)
        require(mat[1]==''.join(m[1] for a,m,src in rows) and
                all(src==rtl for a,m,src in rows),'Independent segments required')
        yield dict(task=name,control='joined',length=len(seq),source=fingerprint(rtl),
                   bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),
                   members=[a for a,m,src in rows]),mat,rtl


def audit(opened,industrial,prefix=None,replay=False):
    for (info,m,src),r in zip(examples(),read(opened),strict=True):
        require(info.items()<=r.items(),'Unexpected coverage data')
        verify(info,r)
        if replay:
            verify(info,challenge.simulate(prefix,m,src))
    for (info,m,src),b in zip(grouped(),read(industrial),strict=True):
        require(info.items()<=b.items(),'Unexpected concatenation')
        verify(info,b)
        require(all(b[k+'_exit']==0 and b[k+'_seconds']>0 and len(b[k+'_sha256'])==64
                    for k in ('compile','run')),'Incomplete industrial execution')

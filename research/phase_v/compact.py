"""Reusable small-model repair tasks, graded by state steps and regenerated HDL."""
from research.phase_iv6.coverage import require,read
from research.phase_ii.audit import fingerprint
from research.phase_ii import challenge
from research.phase_iii.challenges import observation
from task_families.pulse_controls.verify import Grade,d,prepare


def objects():
    return {p.name:p for p,_,_ in d.enroll()}


def examples(industrial=False):
    for p in objects().values():
        seen = set()
        for kind in ('good','alternate')+d.faults(p):
            if industrial and kind not in ('alternate','qualifier'):
                continue
            raw = d.source(p,kind).encode()
            mat,src,expect = prepare(p,raw,'terminal')
            passed = kind in ('good','alternate')
            require(passed==(expect['status']=='pass'),'Missed defect or rejected alternate')
            actual = p.space.run(d.parse(p,raw))
            sig = p.space.signature(actual)
            require((sig in seen)==(kind=='alternate' and not industrial),'Uninformative mutation')
            seen.add(sig)
            yield dict(task=p.name,control=kind,spec=fingerprint(p.spec()),behavior=sig,
                       expect=expect,length=mat[2],source=fingerprint(src),bench=fingerprint(mat[0]),
                       vectors=fingerprint(mat[1])),mat,src


def verify(info,result):
    require(observation(result)==info['expect'],'Wrong HDL outcome')


def run(prefix):
    for i,m,src in examples():
        r = challenge.simulate(prefix,m,src)
        verify(i,r)
        yield dict(i,**r)


def audit(opened,industrial,prefix=None,replay=False):
    for is_industrial,filename in enumerate((opened,industrial)):
        for (i,m,src),r in zip(examples(is_industrial),read(filename),strict=True):
            require(i.items()<=r.items(),'Changed control')
            verify(i,r)
            if is_industrial:
                require(all(r[k+'_exit']==0 and r[k+'_seconds']>0 and len(r[k+'_sha256'])==64
                            for k in ('compile','run')),'Industrial receipt incomplete')
            elif replay:
                verify(i,challenge.simulate(prefix,m,src))

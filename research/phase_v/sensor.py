"""Transfer the pulse-control compiler to a new pair of engineering mechanisms."""
from pathlib import Path
from research.phase_iv6.coverage import require,read,digest
from research.phase_ii.audit import fingerprint
from task_families.sensor_decisions import design
from . import compact
from .compact import challenge,verify


class Grade(compact.Grade):
    @staticmethod
    def identity():
        files = compact.Grade.identity()
        for path in (Path(__file__),Path(design.__file__)):
            files[str(path.relative_to(Path(__file__).resolve().parents[2]))] = digest(path)
        return files


def examples(industrial=False):
    for p in design.objects():
        seen = set()
        for k in ('alternate','decision') if industrial else ('good','alternate')+design.STARTS:
            text = p.source(k).encode()
            m,rtl,result = compact.prepare(p,text,'terminal')
            fn = p.space.signature(p.space.run(compact.d.parse(p,text)))
            require((k in ('good','alternate'))==(result['status']=='pass') and
                    (fn in seen)==(k=='alternate' and not industrial),'Missed fault or false rejection')
            seen.add(fn)
            yield dict(task=p.name,control=k,spec=fingerprint(p.spec()),behavior=fn,
                       expect=result,length=m[2],source=fingerprint(rtl),bench=fingerprint(m[0]),
                       vectors=fingerprint(m[1])),m,rtl


def run(prefix):
    for info,m,z in examples():
        r = challenge.simulate(prefix,m,z)
        verify(info,r)
        yield dict(info,**r)


def audit(opened,industrial,prefix=None,replay=False):
    for native,path in enumerate((opened,industrial)):
        for (info,m,z),r in zip(examples(native),read(path),strict=True):
            require(info.items()<=r.items(),'Changed control')
            verify(info,r)
            if native:
                require(all(r[k+'_exit']==0 and r[k+'_seconds']>0 and len(r[k+'_sha256'])==64
                            for k in ('compile','run')),'Missing industrial evidence')
            elif replay:
                verify(info,challenge.simulate(prefix,m,z))

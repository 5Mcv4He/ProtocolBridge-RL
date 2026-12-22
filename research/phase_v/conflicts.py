"""Conflict rules on explicit state, checked by enumeration and compiled HDL."""
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import require,digest
from task_families.conflict_rules import design
from . import compact,semantics as sem
from .compact import verify,challenge


class Grade(compact.Grade):
    @staticmethod
    def identity():
        files = compact.Grade.identity()
        for path in (Path(__file__),Path(design.__file__)):
            files[str(path.relative_to(Path(__file__).resolve().parents[2]))] = digest(path)
        return files


def truth(p):
    return p.space.pack(p.expected(b) for b in p.space.rows)


def behavior(p,text):
    return p.space.run(design.d.parse(p,text.encode()))


def examples(industrial=False):
    for p in design.cells():
        gold = truth(p)
        seen = set()
        for arm in design.CONTROLS:
            text = p.source(arm)
            actual = behavior(p,text)
            require((actual==gold)==(arm in ('good','alternate')),'Control does not discriminate')
            require((actual in seen)==(arm in ('alternate','rewrite')),'Unexpected alias')
            if arm=='rewrite':
                require(actual==behavior(p,p.source('shared')),'Rewrite changed semantics')
            if arm=='priority':
                require(actual==truth(design.Cell(p.family,not p.policy)),'Policy not isolated')
            seen.add(actual)
            if industrial and arm not in ('alternate','priority','coupled'):
                continue
            m,rtl,result = compact.prepare(p,text.encode(),'terminal')
            yield dict(task=p.name,control=arm,spec=fingerprint(p.spec()),
                       behavior=p.space.signature(actual),expect=result,length=m[2],
                       source=fingerprint(rtl),bench=fingerprint(m[0]),vectors=fingerprint(m[1])),m,rtl


def audit(prefix=None):
    from research.phase_iv6.coverage import read
    root = Path(__file__).resolve().parents[2]/'experiments/phase-v/results'
    for native,name,pin in (
            (False,'conflict-open','8d8e085866af48ebdb7980d17a853aab690c3b42d8282b51c0bf3f0be0bc6ebc'),
            (True,'conflict-vcs','4cdd3068c7b3eefb9d28c89f0def3dbb6909f449dd0f3192a3a113e27a644405')):
        path = root/(name+'.jsonl')
        require(digest(path)==pin,'Controls changed')
        for (info,m,rtl),row in zip(examples(native),read(path),strict=True):
            require(info.items()<=row.items(),'Control input changed')
            verify(info,row)
            if native:
                require(all(row[k+'_exit']==0 and row[k+'_seconds']>0 and len(row[k+'_sha256'])==64
                            for k in ('compile','run')),'Missing evidence')
            elif prefix:
                verify(info,challenge.simulate(prefix,m,rtl))

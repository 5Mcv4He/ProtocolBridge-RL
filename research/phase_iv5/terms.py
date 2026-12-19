"""Distinguish binding port data from evaluating signed endpoint expressions."""
from pathlib import Path
from random import Random
from . import guidance
from .matched import v,require,fingerprint

timing = guidance.timing
FORMS = ('table','names','terms')


def expressions(port,p):
    if port in 'ab':
        return (p.early,p.first,p.shortest),(p.late,p.second,p.longest)
    return (p.shortest,-p.late,-p.first),(p.longest,p.second,-p.early)


def specification(p,form):
    require(form in FORMS,'Unknown presentation')
    base = p.spec()+guidance.GUIDE
    if form=='table':
        return base
    title = 'mode port early late wire_min wire_max first second'
    lines = [title]
    new = []
    for i,mode in enumerate(p.modes):
        for port,w in zip('abyz',mode,strict=True):
            values = [i,port,w.early,w.late,w.shortest,w.longest,w.first,w.second]
            lines.append(' '.join(map(str,values)))
            new.append(' '.join(f'{k}={v}' for k,v in zip(title.split(),values,strict=True)))
    require(base.count('\n'.join(lines))==1,'Table drift')
    if form=='names':
        return base.replace('\n'.join(lines),'\n'.join(new))
    sums = ['Use these substituted, unevaluated signed sums per mode (ps).']
    for i,mode in enumerate(p.modes):
        for port,w in zip('abyz',mode,strict=True):
            left,right = (' + '.join(f'({x})' for x in terms)
                          for terms in expressions(port,w))
            sums.append(f'mode={i} port={port} min={left} max={right}')
    return base+'\n'.join(sums)+'\n'


def panel():
    basis = [s for s in guidance.panel() if s['trial'].startswith('guide-0-')
             and s['policy']=='both' and not s['task'].endswith('_ideal')]
    require(len(basis)==8,'Missing nonideal contracts')
    rng = Random(4573)
    for i in range(5):
        for s in rng.sample(basis,len(basis)):
            p, = [p for p in timing.design.targets() if p.name==s['task']]
            for form in rng.sample(FORMS,3):
                spec = fingerprint(specification(p,form))
                yield dict(s,trial=f"terms-{i}-{s['task']}-{s['origin']}-{form}",
                           arm=form,display=form,spec=spec,generator=v.sha(Path(__file__)),
                           condition=v.api.digest([s['block'],spec]))


def materialize(s,root,prefix=None):
    require(s in panel(),'Unexpected task')
    p, = [p for p in timing.design.targets() if p.name==s['task']]
    root.mkdir(parents=True,exist_ok=True)
    judge = timing.check.Grader(p)
    require(v.api.digest(judge.files)==s['verifier'] and
            v.sha(Path(guidance.__file__))==s['adapter'],'Changed intervention')
    files = {}
    for name,key,text in [('spec.md','spec',specification(p,s['display'])),
                          ('constraints.json','initial',p.start(s['origin']))]:
        dest = root/name
        if not dest.exists():
            dest.write_bytes(text.encode())
        require(v.sha(dest)==s[key]==fingerprint(text),'Drift in input')
        files[name] = dest
    return dict(task_id=p.name,deliverable='constraints.json'),files,judge,type(judge).replay

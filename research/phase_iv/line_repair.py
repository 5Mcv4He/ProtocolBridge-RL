"""From a falsified display success to a fresh, source-linked repair condition."""
from random import Random
from . import boundary, boundary_audit, diagnosis
from .audio_suite import fingerprint, require, v
from .audio_wire import ROOT

SEED = 82479


def starts():
    evidence = ROOT/'display-review.json'
    rejected = boundary_audit.audit(v.read(evidence))
    proof = v.sha(evidence)
    options = []
    for d in boundary.historical():
        s = d['slot']
        if s['trial'] not in rejected:
            continue
        require(s['trial'].startswith('dpi-') and rejected[s['trial']]==fingerprint(d['submission']),
                'Unbound false acceptance')
        options.append((boundary.inventory()[s['task']],d['submission'],'historical_false_accept',
                        dict(parent_study='pixel-budget',parent_trial=s['trial'],
                             parent_condition=s['condition'])))
    for p in boundary.inventory().values():
        if p.adaptive:
            options.append((p,boundary.mutant(p),'line_owner',{}))
    require(len(options)==6,'Missing contract or failed parent')
    for p,text,k,link in options:
        spec = p.spec('repair')
        base = dict(kind='display_boundary',task=p.name,origin=k,initial=fingerprint(text),
                    spec=fingerprint(spec),bank=proof,verifier=v.api.digest(boundary.Grader.identity()),
                    line_study=True,**link)
        yield dict(base,condition=v.api.digest(base)),spec,text


def allocation():
    rng = Random(SEED)
    cases = list(starts())
    rng.shuffle(cases)
    for i,(case,_,_) in enumerate(cases):
        for arm in rng.sample(list(diagnosis.ARMS),4):
            yield dict(case,arm=arm,trial=f'pixel-line-{i:02d}-{arm}',feedback=diagnosis.ARMS[arm],
                       limits=vars(v.Limits(4,arm=='D')))


def materialize(slot,root,prefix=None):
    require(slot in list(allocation()),'Changed line experiment')
    spec,text = next((spec,text) for case,spec,text in starts() if case.items()<=slot.items())
    root.mkdir(exist_ok=True,parents=True)
    files = {}
    for name,body in [('spec.md',spec),('target.sv',text)]:
        f = root/name
        if not f.exists():
            f.write_bytes(body.encode())
        require(f.read_bytes()==body.encode(),'Changed public input')
        files[name] = f
    p = boundary.inventory()[slot['task']]
    return dict(task_id=p.name,deliverable='target.sv'),files,boundary.Grader(p,prefix),boundary.Grader.replay

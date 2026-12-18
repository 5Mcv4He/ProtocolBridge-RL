"""Frozen repair conditions at the combinational service boundary."""
from . import contract, controls, verify
from research.phase_ii import intervention as v
from research.phase_ii.audit import require, fingerprint


def materialize(c,label,root,prefix=None):
    require(label in controls.BAD, 'Invalid starting point')
    root.mkdir(parents=True,exist_ok=True)
    files = {}
    for key,text in [('spec.md',c.spec()),('policy.sv',controls.program(c,label))]:
        f = root/key
        if not f.exists():
            f.write_bytes(text.encode())
        require(v.sha(f)==fingerprint(text),'Changed public file')
        files[key] = f
    meta = dict(task_id=c.name,deliverable='policy.sv')
    return meta,files,verify.Grader(c,prefix),verify.Grader.replay


def allocation(variant):
    for i,label in enumerate(controls.BAD):
        for j,kind in enumerate(contract.PROFILES):
            c = contract.Contract(kind,variant)
            fault = controls.BAD[(i+j)%len(controls.BAD)]
            seed = controls.program(c,fault)
            identity = dict(task=c.name,kind=c.kind,variant=variant,origin=fault,
                            spec=fingerprint(c.spec()),initial=fingerprint(seed),
                            verifier=v.api.digest(verify.identity()))
            yield dict(identity,condition=v.api.digest(identity),feedback='category',arm='A',
                       limits=vars(v.Limits(4,False)),trial=f'service-{variant}-{i}-{j}')


def directed(c,label):
    """Mechanism check on specifically sensitized rows, not a count of source edits."""
    bad = verify.errors(c,controls.program(c,label).encode())
    if label in controls.GOOD:
        require(not bad,'Rejected legal controller')
    else:
        require(bad,'Vacuous change')
    for idx,(want,got) in bad.items():
        pins = dict(zip(c.inputs,map(int,format(idx,'08b'))))
        if label=='reset':
            require(pins['reset'] and want==(0,0,0) and got==(0,0,1),'Wrong reset cause')
        if label=='owner':
            require(not pins['selected'] and not pins['reset'],'Wrong destination')
        if label=='priority':
            key = dict(mailbox='clear',reply='cancel',notify='ack')[c.kind]
            require(pins[key] and not pins['reset'] and sum(a!=b for a,b in zip(want,got))==1,
                    'Unrelated priority error')
        if label=='lifecycle':
            event = dict(mailbox=('valid','drain','complete','selected','good'),
                         reply=('busy','finish','header','valid','selected'),
                         notify=('pending','complete','selected'))[c.kind]
            require(all(pins[k] for k in event) and not pins['reset'],'Incorrect interaction')
            if c.kind=='reply':
                require(not pins['good'] and not pins['cancel'],'Wrong completion')
            if c.kind=='notify':
                require(not pins['ack'] and (not pins['good'] or pins['full']),'Wrong event')
    return sorted(bad)

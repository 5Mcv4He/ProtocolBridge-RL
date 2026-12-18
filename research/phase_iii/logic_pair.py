"""Fresh matched delivery study with fully crossed representation order."""
from task_families.decision_logic import session as sv
from . import receiver, named, cells
from .exchange import require,v,fingerprint


def inputs(cell,origin,arm):
    raw = dict(cells.controls.examples(cell))[origin]
    if arm=='N':
        return {'spec.md':named.spec(cell),'decision.json':named.encode(cell,raw).decode()}
    require(arm=='S','Unexpected arm')
    return {'spec.md':sv.spec(cell),'decision.sv':sv.convert(cell,raw)}


def allocation():
    for block in range(2):
        for j,a in enumerate(receiver.assignment()):
            cell = cells.generate.Cell(a['kind'])
            n = named.treatment(a)
            bundle = inputs(cell,a['origin'],'S')
            identity = dict(parent=a['condition'],spec=fingerprint(bundle['spec.md']),
                initial=fingerprint(bundle['decision.sv']),verifier=v.api.digest(sv.identity()))
            s = dict(a,**identity,condition=v.api.digest(identity),arm='S')
            for i,slot in enumerate((n,s) if (j+block)%2==0 else (s,n)):
                yield dict(slot,trial=f'logic-{block}-{j:02d}-{i}',block=block)


def materialize(slot,root,prefix=None):
    c = cells.generate.Cell(slot['kind'])
    bundle = inputs(c,slot['origin'],slot['arm'])
    folder = root/slot['condition']
    folder.mkdir(parents=True,exist_ok=True)
    paths = {}
    for key,content in bundle.items():
        path = folder/key
        if not path.exists():
            path.write_bytes(content.encode())
        require(path.read_bytes()==content.encode(),'Material drift')
        paths[key] = path
    mode = slot['arm']=='S'
    filename = 'decision.sv' if mode else 'decision.json'
    meta = dict(task_id=c.name,deliverable=filename)
    grader = sv.Grader if mode else named.Grader
    require(v.sha(paths[filename])==slot['initial'] and v.sha(paths['spec.md'])==slot['spec'],
            'Different start')
    return meta,paths,grader(c,prefix),grader.replay


def controls(prefix=None):
    from tempfile import TemporaryDirectory
    from pathlib import Path
    for k in cells.generate.RULES:
        cell = cells.generate.Cell(k)
        for label,raw in cells.controls.examples(cell):
            text = sv.convert(cell,raw)
            expected = cells.failures(cell,raw.decode())
            require(expected==named.independent(cell,named.encode(cell,raw))
                    ==sv.errors(cell,sv.tree(cell,text.encode())),'Different error sets')
            for role in sv.verify.MODES:
                with TemporaryDirectory() as tmp:
                    p = Path(tmp)/'decision.sv'
                    p.write_text(text)
                    r = sv.Grader(cell,prefix).evaluate(p,role)
                    require(r['reward']==int(label in ('reference','disjoint')),'Wrong control')
                    base = sv.verify.judge(cell,raw,role,prefix)
                    require(all(sv.base.stable(r)[key]==sv.base.stable(base)[key] for key in
                                ('bench','observation','category','reward','checked')),'Role drift')
                    yield dict(r,label=label,errors=len(expected))

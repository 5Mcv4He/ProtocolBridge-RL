"""A different delivery on the same timing paths. No evaluation input in the workspace."""
from pathlib import Path
import json

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from .patch import parent, PLAN, PROOF, Grader, origins, qualify, GOAL, HOME, ROOT, read, sha, require

RUNNER = 'task_families.io_patch_v1.task'
SDK = HOME/'patch-sdk'
replay = parent.replay


def specification(table):
    text = (parent.HERE/'spec.md').read_text()
    top,rest = text.split('Edit only')
    _,limits = rest.split('| Input |',1)
    return top.replace('Repair a','Submit a correction to a')+"""An earlier budget was applied to the port paths. The measured table below
uses picoseconds, with [min, max] for each port. The first value controls
hold and the second controls setup.

```json
"""+json.dumps(table,indent=2)+"""
```

Edit only `patch.json`. Submit all needed changes as one ASCII JSON object
of at most 512 bytes. For each field to change use its name (`a.min`,
`a.max`, and so on) exactly once, with a nonzero signed integer to ADD to
the current value in ps. Omit unchanged fields. For instance, a change
from 53 to 46 ps is −7. Replace the placeholder with your complete patch.
An empty object applies the table unchanged. Only the eight listed fields
can be adjusted. The resulting values must each be in −3000 through
3000 ps, with min ≤ max for each port. All eight values are checked.

| Input |"""+limits


def material(key,create=False):
    proof = read(PROOF)
    require(proof['plan']==sha(PLAN),'Wrong patch gate')
    qualify(proof['jobs'])
    z = read(PLAN)
    table, = [t for k,t,_ in origins() if k==key]
    meta = dict(task_id='io_patch_'+key.replace('-','_'),base_task_id=parent.BASE,condition='patch_'+key,
                origin=key,goal=GOAL,deliverable='patch.json',gate_sha256=sha(PROOF))
    files = {'task.json':json.dumps(meta,indent=2)+'\n','spec.md':specification(table),
             'workspace/patch.json':'{"field": null}\n'}
    deps = dict(z['sources'])
    for f in [PLAN,PROOF]:
        deps[str(f.relative_to(ROOT))] = sha(f)
    for n,text in files.items():
        f = ROOT/'tasks'/meta['task_id']/n
        if create:
            f.parent.mkdir(parents=True,exist_ok=True)
            with f.open('xb') as stream:
                stream.write(text.encode())
        require(f.read_bytes()==text.encode(),'Changed start')
        deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,files,deps,z


def bind(z):
    key = z['start_condition'].removeprefix('patch_')
    meta,_,deps,design = material(key)
    trial, = z['trials']
    require(z['runtime']==RUNNER and meta['task_id']==trial['task_id'] and z['feedback']=='category'
            and z['base_task_id']==parent.BASE and z['goal']==GOAL and z['start_condition']==meta['condition']
            and sha(z['config'])==design['config'] and deps.items()<=z['source_files'].items()
            and run_v4.unchanged(z),'Different contract')
    return Grader(z['config'],key)


def eligible(key):
    from .acceptance import validate
    meta,files,deps,z = material(key)
    f = SDK/(key+'.json')
    validate(key,read(f))
    deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,deps


def run(planfile,trial_id,out,sudo_password=None):
    z = read(planfile)
    g = bind(z)
    _,deps = eligible(g.key)
    require(deps.items()<=z['source_files'].items(),'Missing worker evidence')
    active = feedback.adapter(run_v4,None,g.goal,'category')
    active.graders = lambda key:(g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)

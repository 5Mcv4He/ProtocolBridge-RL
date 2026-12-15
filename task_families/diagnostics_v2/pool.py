"""Query generated diagnostic objectives, rebuild qualified materials and run native sessions."""
import argparse
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from task_families.diagnostics_v1 import generate as old
from task_families.diagnostics_v1.bank import Grader
from task_families.repair_conditions_v2 import require
from .batch import HOME, OLD, ROOT, RUNNER, qualify, read, sha


def material(base,goal):
    freeze=HOME/'gates'/(base+'-plan.json')
    proof=HOME/'gates'/(base+'.json')
    z,r=read(freeze),read(proof)
    require(r['plan_sha256']==sha(freeze) and z['contract']['task_id']==base
            and goal in z['manifests'],'Wrong object, objective or gate')
    qualify(z,r)
    meta=dict(task_id='diag_'+goal+'_'+base,base_task_id=base,goal=goal,deliverable='tests.json',
              condition='diagnostics-batch-v2',gate_sha256=sha(proof),candidate_sha256=z['manifests'][goal])
    files={'task.json':json.dumps(meta,indent=2)+'\n','workspace/tests.json':'[]\n',
           'spec.md':old.describe(z['contract'],goal)}
    deps=dict(z['sources'])
    for f in [freeze,proof,Path(__file__).resolve(),OLD/'candidates.json',OLD/'objects.json',
              ROOT/'environment/native_tools/run_v4.py',ROOT/'environment/diagnostic_input_v1.py',
              ROOT/'scripts/diagnostic_candidates_v1.py',Path(old.__file__).resolve()]:
        deps[str(f.relative_to(ROOT))]=sha(f)
    return meta,files,deps,z


def resolve(base,goal,create=False):
    legacy=[base,goal] in read(OLD/'selection.json')['failure_guided']
    meta,files,deps,z=(old.material if legacy else material)(base,goal)
    folder=ROOT/'tasks'/meta['task_id']
    if create:
        (folder/'workspace').mkdir(parents=True)
        for n,v in files.items():
            (folder/n).write_bytes(v.encode())
    for n,v in files.items():
        file=folder/n
        require(file.read_bytes()==v.encode(),'Unmatched material')
        deps[str(file.relative_to(ROOT))]=sha(file)
    return meta,deps,z,feedback.RUNNER if legacy else RUNNER


def query(domain=None,base=None,goal=None,fault=None,status=None):
    objects={c['task_id']:c for c in read(OLD/'objects.json')}
    previous=read(OLD/'selection.json')['failure_guided']
    for row in read(OLD/'candidates.json')['attempts']:
        k,g=row['base'],row['goal']
        c=objects[k]
        kind='fifo' if 'depth' in c else 'ahb' if 'base' in c else 'apb'
        mechanisms=['reject_full_exchange'] if g=='shortest_exchange' else list(row.get('faults',[]))
        if ((domain and kind!=domain) or (base and k!=base) or
                (goal and g!=goal) or (fault and fault not in mechanisms)):
            continue
        data=dict(row,domain=kind,required_faults=mechanisms,
                  status='declined' if 'reason' in row else 'candidate')
        if [k,g] in previous or (HOME/'gates'/(k+'.json')).is_file():
            meta,_,_,runtime=resolve(k,g)
            data.update(status='qualified',task_id=meta['task_id'],gate=meta['gate_sha256'],runtime=runtime)
        if not status or status==data['status']:
            yield data


def bind(plan):
    trial,=plan['trials']
    meta,deps,z,runtime=resolve(plan['base_task_id'],plan['goal'])
    require(runtime==plan['runtime']==RUNNER and meta['task_id']==trial['task_id']
            and sha(plan['selector_file'])==z['reserved_commitment']
            and sha(plan['config'])==z['config_sha256'] and deps.items()<=plan['source_files'].items()
            and run_v4.unchanged(plan),'Deployment mismatch')
    grader=Grader(z['contract'],plan['goal'],plan['config'],read(plan['selector_file'])['bit'])
    grader.transport=feedback.ShortJob(plan['config'])
    return grader


def run(planfile,trial_id,out,sudo_password=None):
    plan=read(planfile)
    g=bind(plan)
    active=feedback.adapter(run_v4,g.c,g.goal,plan['feedback'])
    active.graders=lambda key:(g.grade,lambda source,dest:g.grade(source,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    plan=read(Path(folder)/'freeze.json')
    g=bind(plan)
    return feedback.adapter(check_native_replay_v4,g.c,g.goal,plan['feedback']).check(folder)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('domain','base','goal','fault','status'):
        parser.add_argument('--'+key)
    parser.add_argument('--create',action='store_true',help='Materialize one qualified pair in a fresh task folder')
    args=vars(parser.parse_args())
    if args.pop('create'):
        resolve(args['base'],args['goal'],True)
    else:
        for row in query(**args):
            print(json.dumps(row))

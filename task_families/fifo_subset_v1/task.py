"""Same source bytes, different minima for detection and isolation."""
from hashlib import sha256
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from scripts.exchange_reduction_v1 import deletion_only
from task_families.diagnostics_v1.bank import Grader
from task_families.diagnostics_v3.reduction import replay
from task_families.probe_reduction_v1.task import Trim
from . import sweep
from .sweep import HOME, ROOT, EID, GOALS, parent, parse, read, require, sha

RUNNER = 'task_families.fifo_subset_v1.task'
PLAN = HOME/'fifo-subset-plan.json'
PROOF = HOME/'fifo-subset.json'
SDK = HOME/'fifo-subset-sdk'


def target(goal):
    require(goal in GOALS,'Unknown deletion goal')
    return read(sweep.STUDY)['offline']['first_one_based'][goal]


class Reduction(Trim):
    def __init__(self,goal,z,initial,config,selector):
        Grader.__init__(self,z['contract'],goal,config,selector)
        self.initial = initial
        self.limit = len(target(goal))
        self.transport = feedback.ShortJob(config)
        self.sources.update(dependencies())


def dependencies():
    paths = [Path(__file__).resolve(),Path(__file__).resolve().with_name('acceptance.py'),
             ROOT/'task_families/diagnostics_v3/reduction.py',ROOT/'task_families/probe_reduction_v1/task.py',
             ROOT/'scripts/diagnostic_replay_v1.py',ROOT/'scripts/exchange_reduction_v1.py',
             ROOT/'scripts/sequence_acceptance_v1.py',sweep.PLAN]
    return {str(p.relative_to(ROOT)):sha(p) for p in paths}


def cases(goal):
    _,_,_,src,rows = parent(goal)
    good = [rows[i-1] for i in target(goal)]
    yield 'original',src.read_bytes(),0
    for name,seq,want in [('drop',good[:-1],0),('prefix',rows[:len(good)],0),('minimum',good,1),
                         ('reverse',rows[::-1],None),('edit',[[1,99,0]]+good[1:],None)]:
        require(deletion_only(rows,seq)==(want is not None),'Bad scope control')
        yield name,json.dumps(seq).encode(),want


def plan():
    frozen = read(sweep.PLAN)
    require(frozen==sweep.design(),'Stale sweep plan')
    tests = {g:[dict(name=k,source=sha256(b).hexdigest(),target=y) for k,b,y in cases(g)] for g in GOALS}
    return dict(sources={**frozen['sources'],**dependencies()},tests=tests,config=frozen['config'],
                builds=8,additional_sdk_builds=6,model_starts=0,window=frozen['window'],
                scope='Only after the full sweep. Recompile every admissible control separately. '
                      'Same length inadequate prefix, too short, long and optimum. '
                      'Ordering and pin edits must not start a job. Never infer general FIFO minima.')


def confirmed():
    large = read(sweep.PROOF)
    frozen = read(sweep.PLAN)
    require(large['plan']==sha(sweep.PLAN) and large['bank']==frozen['bank']
            and large['source']==frozen['source'] and large['compile_exit']==large['simulation_exit']==0
            and large['observed']==3145728 and large['actual']==frozen['prediction']
            and read(PLAN)==plan(),'Unconfirmed minima')
    for goal in GOALS:
        require(len(target(goal))==min(map(int,large['actual']['counts'][goal])),'Wrong minimum')


def qualify(proof):
    confirmed()
    require(proof['plan']==sha(PLAN) and proof['scan']==sha(sweep.PROOF)
            and set(proof['jobs'])==set(GOALS),'Unbound controls')
    seen = set()
    for goal in GOALS:
        c = parent(goal)[0]['contract']
        jobs = proof['jobs'][goal]
        require(set(jobs)=={k for k,*_ in cases(goal)},'Missing challenge')
        for name,raw,want in cases(goal):
            job = jobs[name]
            require(job['goal']==goal and job['reward']==want and job['evaluation_role']=='terminal'
                    and job['source_sha256']==sha256(raw).hexdigest(),'Changed control')
            if want is None:
                require(not job['verification_complete'] and job['category']=='invalid_submission'
                        and 'compile_exit' not in job,'Scope violation executed')
                continue
            require(job['verification_complete'] and job['checked']==6*len(parse(c,raw))
                    and job['compile_exit']==job['simulation_exit']==0
                    and job['evidence_sha256'] not in seen,'Missing pin evidence')
            seen.add(job['evidence_sha256'])
        require(jobs['prefix']['detected']<4 and jobs['original']['distinct_signatures']==5
                and jobs['minimum']['distinct_signatures']==(4 if goal=='detect' else 5),
                'Unwitnessed distinction')


def execute(config,selector,out,before=None):
    confirmed()
    proof = dict(plan=sha(PLAN),scan=sha(sweep.PROOF),jobs={})
    for goal in GOALS:
        z,_,_,_,rows = parent(goal)
        require(sha(config)==z['config_sha256'] and sha(selector)==z['reserved_commitment'],'Wrong inputs')
        g = Reduction(goal,z,rows,config,read(selector)['bit'])
        proof['jobs'][goal] = {}
        for label,raw,want in cases(goal):
            path = out/goal/label
            if before and not path.exists():
                before()
                path.parent.mkdir(exist_ok=True,parents=True)
                src = path.with_suffix('.json')
                with src.open('xb') as stream:
                    stream.write(raw)
                g.grade(src,path,'terminal')
            job = replay(g,path,'terminal',sha256(raw).hexdigest())
            require(job['reward']==want,'Unexpected engineering result')
            proof['jobs'][goal][label] = job
    qualify(proof)
    return proof


def material(goal,create=False):
    qualify(read(PROOF))
    z,files,deps,path,seq = parent(goal)
    base = z['contract']['task_id']
    meta = dict(task_id='subset_'+goal+'_'+base,base_task_id=base,goal=goal,condition='delete_'+goal,
                deliverable='tests.json',origin=EID,gate_sha256=sha(PROOF))
    files['task.json'] = json.dumps(meta,indent=2)+'\n'
    files['workspace/tests.json'] = path.read_text()
    files['spec.md'] += """
## Reduce a captured sequence

Submit a shortest subsequence of this file that meets the objective above.
Only delete entire rows. Keep the order and all field values, including
unused pins. Repeated rows may occur only as often as the input permits.
The original file already separates every device but is too long.
A shorter file that misses the objective also fails. Any tied minimum
is acceptable. The extra defect is evaluated for detection only.
"""
    deps.update(dependencies())
    for p in (PLAN,PROOF,sweep.PROOF):
        deps[str(p.relative_to(ROOT))] = sha(p)
    for n,text in files.items():
        f = ROOT/'tasks'/meta['task_id']/n
        if create:
            f.parent.mkdir(exist_ok=True,parents=True)
            with f.open('xb') as stream:
                stream.write(text.encode())
        require(f.read_bytes()==text.encode(),'Changed deletion material')
        deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,files,deps,z


def eligible(goal):
    from .acceptance import validate
    meta,_,deps,_ = material(goal)
    path = SDK/(goal+'.json')
    validate(goal,meta,read(path))
    deps[str(path.relative_to(ROOT))] = sha(path)
    return meta,deps


def bind(z):
    goal = z['goal']
    meta,_,deps,design = material(goal)
    trial, = z['trials']
    require(z['runtime']==RUNNER and z['base_task_id']==meta['base_task_id']
            and trial['task_id']==meta['task_id'] and z['feedback']=='category'
            and z['start_condition']==meta['condition'] and deps.items()<=z['source_files'].items()
            and run_v4.unchanged(z) and sha(z['config'])==design['config_sha256']
            and sha(z['selector_file'])==design['reserved_commitment'],'Unknown subset task')
    return Reduction(goal,design,parent(goal)[-1],z['config'],read(z['selector_file'])['bit'])


def run(planfile,trial_id,out,sudo_password=None):
    z = read(planfile)
    require(eligible(z['goal'])[1].items()<=z['source_files'].items(),'Unqualified start')
    g = bind(z)
    active = feedback.adapter(run_v4,g.c,g.goal,'category')
    active.graders = lambda key:(g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)

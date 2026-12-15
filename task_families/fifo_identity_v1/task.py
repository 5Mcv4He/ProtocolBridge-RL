"""Repair one ID in an existing stimulus. The parent checker and four mutants are unchanged."""
from hashlib import sha256
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from task_families.diagnostics_v3.reduction import Reducer, Grader, replay
from .exhaust import HOME, ROOT, GOAL, PLAN, REPORT, require, read, sha, parent, parse, plan, wins

GATE = HOME/'id-repair-plan.json'
RECEIPT = HOME/'id-repair.json'
SDK = HOME/'id-repair-sdk.json'
RUNNER = 'task_families.fifo_identity_v1.task'


def permitted(initial,rows):
    return (len(initial)==len(rows) and all(a[0]==b[0] for a,b in zip(initial,rows))
            and sum(x!=y for a,b in zip(initial,rows) for x,y in zip(a,b))<=1)


class Repair(Reducer):
    def __init__(self,z,rows,config,selector):
        Grader.__init__(self,z['contract'],GOAL,config,selector)
        self.initial = rows
        self.transport = feedback.ShortJob(config)
        for file in (Path(__file__).resolve(),ROOT/'task_families/diagnostics_v3/reduction.py',
                     ROOT/'scripts/diagnostic_replay_v1.py'):
            self.sources[str(file.relative_to(ROOT))] = sha(file)

    def rejection(self,raw,role):
        require(role in ('public','terminal','heldout'),'Unknown role')
        try:
            rows = parse(self.c,raw)
        except ValueError:
            return None
        if not permitted(self.initial,rows):
            return dict(schema='single-id-repair-v1',goal=GOAL,source_sha256=sha256(raw).hexdigest(),
                        grader_sha256=sha(__file__),verification_complete=False,category='invalid_submission',
                        reward=None,evaluation_role=role)


def changed(rows,i,k,n):
    result = [r[:] for r in rows]
    result[i][k] = n
    return result


def cases(eid):
    z,_,_,src,rows = parent(eid)
    c = z['contract']
    yield 'actual',src.read_bytes(),0
    hit = read(PLAN)['winners']
    for i,(row,col,value) in enumerate(hit):
        good = changed(rows,row,col,value)
        require(wins(c,good),'Ineffective correction')
        yield f'correct-{i}',json.dumps(good).encode(),1
    # Changing the unused retirement pin on a push must still be outside the one-edit scope.
    j = next(k for k,r in enumerate(rows) if r[0]==1 and k!=row)
    extra = changed(good,j,2,good[j][2]^1)
    require(wins(c,extra) and not permitted(rows,extra),'Missing scope control')
    yield 'two',json.dumps(extra).encode(),None
    yield 'wrong',json.dumps(changed(rows,j,2,rows[j][2]^1)).encode(),0
    yield 'opcode',json.dumps(changed(rows,j,0,0)).encode(),None
    yield 'short',json.dumps(rows[:-1]).encode(),None
    yield 'bool',json.dumps(changed(rows,j,2,False)).encode(),None


def design(eid):
    z,_,deps,_,_ = parent(eid)
    deps.update({str(f.relative_to(ROOT)):sha(f) for f in (Path(__file__).resolve(),PLAN,
            ROOT/'task_families/diagnostics_v3/reduction.py',ROOT/'scripts/diagnostic_replay_v1.py',
            ROOT/'scripts/sequence_acceptance_v1.py',Path(__file__).with_name('acceptance.py').resolve(),Path(__file__).with_name('gate.py').resolve())})
    require(read(PLAN)==plan(eid),'Stale prediction')
    tests = [dict(label=k,source=sha256(raw).hexdigest(),reward=v) for k,raw,v in cases(eid)]
    return dict(episode=eid,sources=deps,tests=tests,config=z['config_sha256'],window=sha(HOME/'window.json'),
                builds=sum(x['reward'] is not None for x in tests),additional_sdk_builds=3,model_starts=0,
                scope='Require full neighborhood agreement before individual replays. All controls fresh. '
                      'Scope violations unscored. No model trial under this gate.')


def qualify(frozen,report,jobs):
    eid = frozen['episode']
    _,_,_,_,rows = parent(eid)
    require(frozen==design(eid) and report['plan']==sha(PLAN)
            and report['source']==read(PLAN)['parent'] and report['bank']==read(PLAN)['bank']
            and report['observed']==len(rows)**2*512*6 and report['unchanged']==2*len(rows)
            and report['winners']==read(PLAN)['winners'] and report['compile_exit']==report['simulation_exit']==0,
            'Incomplete sweep')
    require(len(jobs)==len(frozen['tests']),'Missing control')
    seen = set()
    for job,exp in zip(jobs,frozen['tests']):
        require(job['goal']==GOAL and job['source_sha256']==exp['source'] and job['evaluation_role']=='terminal'
                and job['reward']==exp['reward'],'Wrong control result')
        if exp['reward'] is None:
            require(job['category']=='invalid_submission' and not job['verification_complete']
                    and 'compile_exit' not in job,'Illegal input scored')
        else:
            require(job['verification_complete'] and job['checked']==6*len(rows)
                    and job['detected']==3+exp['reward'] and job['compile_exit']==job['simulation_exit']==0
                    and job['evidence_sha256'] not in seen,'Unverified detection')
            seen.add(job['evidence_sha256'])


def material(eid,create=False):
    z,files,deps,src,rows = parent(eid)
    receipt = read(RECEIPT)
    require(receipt['gate']==sha(GATE) and receipt['sweep']==sha(REPORT) and read(GATE)['episode']==eid,
            'Unmatched qualification')
    qualify(read(GATE),read(REPORT),receipt['jobs'])
    base = z['contract']['task_id']
    meta = dict(task_id='repair_id_'+base,base_task_id=base,condition='one_identity',origin=eid,
                deliverable='tests.json',goal=GOAL,gate_sha256=sha(RECEIPT))
    files['spec.md'] += """
## Repair the existing diagnostic

The supplied delivery misses one of the four specified faulty devices.
Keep all rows, their order and every opcode. You may replace at most one
integer ID in the entire sequence (including unused pins). Whitespace is
irrelevant. The unchanged file is a valid failing test. Submit the entire
array. Your repaired test must still expose all four faults.
"""
    files['task.json'] = json.dumps(meta,indent=2)+'\n'
    files['workspace/tests.json'] = src.read_text()
    root = ROOT/'tasks'/meta['task_id']
    if create:
        (root/'workspace').mkdir(parents=True)
    deps.update(read(GATE)['sources'])
    for n,text in files.items():
        f = root/n
        if create:
            with f.open('xb') as stream:
                stream.write(text.encode())
        require(f.read_bytes()==text.encode(),'Wrong material')
        deps[str(f.relative_to(ROOT))] = sha(f)
    for f in (REPORT,RECEIPT,GATE):
        deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,files,deps,z


def bind(z):
    eid = read(GATE)['episode']
    meta,_,deps,design = material(eid)
    trial, = z['trials']
    require(z['runtime']==RUNNER and z['goal']==GOAL and z['base_task_id']==meta['base_task_id']
            and trial['task_id']==meta['task_id'] and z['feedback']=='category'
            and z['start_condition']==meta['condition'] and deps.items()<=z['source_files'].items()
            and run_v4.unchanged(z) and sha(z['config'])==design['config_sha256']
            and sha(z['selector_file'])==design['reserved_commitment'],'Unknown repair condition')
    return Repair(design,parent(eid)[-1],z['config'],read(z['selector_file'])['bit'])


def run(planfile,trial_id,out,sudo_password=None):
    from .acceptance import validate
    z = read(planfile)
    key = read(GATE)['episode']
    validate(key,material(key)[0],read(SDK))
    require(z['source_files'][str(SDK.relative_to(ROOT))]==sha(SDK),'SDK not frozen')
    g = bind(z)
    active = feedback.adapter(run_v4,g.c,g.goal,'category')
    active.graders = lambda key:(g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)

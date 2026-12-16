"""Rebind real checker stimuli to the original control bank with a narrower edit scope."""
import json
from hashlib import sha256
from pathlib import Path
import time

from research import cross_model_fifo_edit as edit
from research.cross_model_v1 import campaign as c
from research.cross_model_v1.episode import read,sha,save
from research.cross_model_v1.transport import require
from task_families.diagnostics_v1 import bank
from task_families.diagnostics_v3 import reduction

FILES = tuple(map(Path,(__file__,edit.__file__,bank.__file__,reduction.__file__)))
SCHEDULE = tuple(p+'-'+k for p,k in edit.TASKS)


class EditBank(reduction.Reducer):
    def __init__(self,info,base,config):
        bank.Grader.__init__(self,edit.C,info['goal'],config,base.selector)
        require(self.c==base.c and self.goal==base.goal and self.sources==base.sources,'Parent mismatch')
        self.info = info
        self.transport = base.transport

    def rejection(self,raw,role):
        require(role in ('public','terminal','heldout'),'Unexpected grade role')
        try:
            rows = edit.objects.parse(self.c,raw)
        except ValueError:
            return None  # Existing parser handles ordinary malformed files.
        parent,seq,goal = edit.seed(*self.info['parent'].split('-',1))
        require(self.goal==goal and parent['terminal']['source_sha256']==self.info['source'],'Drift')
        if len(rows)!=len(seq) or edit.changes(rows,seq)>self.info['budget']:
            return dict(schema='fifo-cell-scope-v1',evaluation_role=role,category='invalid_submission',
                        reward=None,verification_complete=False,goal=self.goal,grader_sha256=sha(__file__),
                        source_sha256=sha256(raw).hexdigest())


def evidence(trial):
    require(trial in SCHEDULE,'Unknown stimulus')
    frozen = read(edit.OUTPUT)
    require(all(sha(p)==frozen['sources'][Path(p).name] for p in
                (edit.__file__,edit.objects.__file__,edit.bench.__file__,edit.oracle.__file__)),
            'Changed replay dependencies')
    info = frozen['records'][trial]
    d,rows,goal = edit.seed(*trial.split('-',1))
    require(info['source']==d['terminal']['source_sha256'] and info['parent']==trial
            and info['goal']==goal and info['length']==len(rows) and not edit.sufficient(rows,goal),
            'Invalid origin')
    fixed = [row[:] for row in rows]
    for i,j,x in info['edits']:
        fixed[i][j] = x
    require(edit.changes(rows,fixed)==info['budget'] and edit.sufficient(fixed,goal),'Bad witness')
    return d,info,fixed


def bind(trial,config,entries,folder=None):
    d,info,fixed = evidence(trial)
    name = d['task']['task_id']
    entry, = [e for e in entries.values() if e['task_id']==name]
    plan = config['activities'][name]
    _,_,g,_ = c.resolve(entry,plan)
    grader = EditBank(info,g,plan['config'])
    if folder is not None:
        rebuilt,seq = edit.material(*trial.split('-',1),folder)
        require(rebuilt.items()<=info.items() and seq==fixed and sha(folder/'tests.json')==info['source']
                and sha(folder/'spec.md')==info['spec'],'Starter mismatch')
    return grader


def cases(trial):
    d,info,fixed = evidence(trial)
    failed = json.loads(d['submission'])
    near = [r[:] for r in fixed]
    # Preserve every operation and change one otherwise unused input on a push.
    near[0][2] ^= 1
    require(edit.sufficient(near,info['goal']) and edit.changes(failed,near)>info['budget'],
            'Need a sufficient out-of-scope comparison')
    return {'parent':(d['submission'].encode(),0),'repair':(json.dumps(fixed).encode(),1),
            'over_budget':(json.dumps(near).encode(),None),'short':(json.dumps(failed[:-1]).encode(),None)}


def plan(home):
    policy = home/'paired-policy.json'
    cfg = read(policy)
    bundle = home/'bundle.json'
    require(sha(bundle)==cfg['bindings'] and c.unchanged(cfg) and c.code()==cfg['source_files'],
            'Changed primary resources')
    entries,_ = c.inventory(edit.HOME/'registry')
    jobs = []
    for trial in SCHEDULE:
        bind(trial,read(bundle),entries)
        for role in ('public','terminal'):
            for label,(raw,target) in cases(trial).items():
                jobs.append(dict(parent=trial,role=role,label=label,source=sha256(raw).hexdigest(),target=target))
    return dict(schema='fifo-repair-gate-v1',policy=sha(policy),lab=sha(edit.OUTPUT),
                sources={p.name:sha(p) for p in FILES},jobs=jobs,max_jobs=12,seconds=900,
                concurrency=1,model_calls=0,stop='On missing records, tool failure or scope discrepancy')


def gate(home,monitor):
    root = home/'fifo-gate'
    frozen = root/'plan.json'
    cfg = read(home/'paired-policy.json')
    capacity = c.resource_check(monitor,cfg)
    entries,_ = c.inventory(edit.HOME/'registry')
    spec = read(frozen)
    require(plan(home)==spec,'Plan differs')
    with c.exclusive(home/'primary'), c.exclusive(root):
        if not (root/'start.json').exists():
            save(root/'start.json',dict(plan=sha(frozen),start=time.time()))
        start = read(root/'start.json')
        results = []
        seen = set()
        for i,job in enumerate(spec['jobs']):
            trial,role = job['parent'],job['role']
            g = bind(trial,read(home/'bundle.json'),entries)
            raw,target = cases(trial)[job['label']]
            dest = root/f'control-{i:02d}'
            if not dest.exists():
                require(time.time()<min(start['start']+spec['seconds'], *[b['deadline_utc_seconds']
                        for b in cfg['providers'].values()]) and sha(frozen)==start['plan']
                        and spec==plan(home),'Time or source changed')
                capacity(dict(kind='activity',public_tests=4,domain='fifo'))
                dest.mkdir()
                (dest/'tests.json').write_bytes(raw)
                g.grade(dest/'tests.json',dest/'run',role)
            require(sha(dest/'tests.json')==job['source'],'Wrong stimulus')
            record = reduction.replay(g,dest/'run',role,job['source'])
            require(record['evaluation_role']==role and record['reward']==target
                    and record['verification_complete']==(target is not None),'Wrong outcome')
            if target is None:
                require('compile_exit' not in record and record['category']=='invalid_submission',
                        'Scope not enforced')
            else:
                require(record['compile_exit']==record['simulation_exit']==0
                        and record['checked']==6*len(json.loads(raw)) and record['evidence_sha256'] not in seen
                        and (record['distinct_signatures']==5 if g.goal=='isolate'
                             else record['detected']==4)==bool(target),'Missing pin checks')
                seen.add(record['evidence_sha256'])
            stats={k:record[k] for k in ('compile_seconds','simulation_seconds','wall_seconds',
                'checked','distinct_signatures','detected','vcs','category','reward','evidence_sha256') if k in record}
            results.append(dict(**job,metrics=stats,receipt=sha(dest/'run/result.json')))
            print(i,trial,role,job['label'],record['category'],flush=True)
        require(len(seen)==spec['max_jobs'],'Job count differs')
        return dict(schema='fifo-repair-controls-v1',plan=start['plan'],results=results,model_starts=0)

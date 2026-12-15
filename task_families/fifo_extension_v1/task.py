"""Keep an actual full-exchange reproducer, add the fewest cycles for fault isolation."""
from hashlib import sha256
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.ahb_admission_v1 import write_new
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from scripts.diagnostic_replay_v1 import replay as diagnostic
from task_families.diagnostics_v1.bank import Grader, parse
from .minimum import BASE, GOAL, HOME, ROOT, pool, read, require, sha, select, signature

RUNNER = 'task_families.fifo_extension_v1.task'
DIR = 'task_families/fifo_extension_v1/'
PLAN = HOME/'extension-plan.json'
PROOF = HOME/'extension.json'


def witness(prefix):
    # A wrong incoming comparison and a full rejection both latch until reset.
    # In the non-colliding case one can instead pop the second element correctly.
    if prefix[-1][1]!=prefix[-1][2]:
        return [[4,0,0],[1,7,0],[2,8,8],[0,0,0]]
    old = prefix[1][1]
    return [[2,old^128,old],[2,0,prefix[2][1]^128],[0,0,0]]


def controls(prefix):
    shortest = prefix+witness(prefix)
    changed = [row[:] for row in shortest]
    changed[0][2] ^= 1
    return [('baseline',prefix,0),('minimum',shortest,1),('missing_idle',shortest[:-1],0),
            ('overlong',shortest+[[0,0,0]],0),('changed_prefix',changed,None)]


def lineage():
    _,files,deps,z = pool.material(BASE,GOAL)
    for f in [Path(__file__).resolve(),ROOT/DIR/'minimum.py',ROOT/'scripts/diagnostic_replay_v1.py',
              HOME/'window.json',HOME/'C/results.json',HOME/'D/results.json']:
        deps[str(f.relative_to(ROOT))] = sha(f)
    groups = {}
    for effect, entries in select().items():
        first,raw,prefix = entries[0]
        for _,artifact,_ in entries:
            for f in (artifact, artifact.parent.parent/'manifest.json'):
                deps[str(f.relative_to(ROOT))] = sha(f)
        label = 'collision' if effect[1]==effect[3] else 'distinct'
        require(label not in groups and len(prefix)==4 and [r[0] for r in prefix]==[1,1,1,3]
                and prefix[3][2]==prefix[0][1],'Unrecognized history')
        groups[label] = (first,raw,prefix)
    require(set(groups)=={'collision','distinct'},'Missing contrasting prefix')
    return groups,files,deps,z


class Extension(Grader):
    def __init__(self, z, prefix, config, bit):
        super().__init__(z['contract'], GOAL, config, bit)
        self.prefix = prefix
        self.limit = len(prefix)+len(witness(prefix))
        self.transport = feedback.ShortJob(config)
        self.sources[DIR+'task.py'] = sha(__file__)

    def changed(self, raw):
        try:
            return parse(self.c,raw)[:len(self.prefix)]!=self.prefix
        except ValueError:
            return False  # Base parser classifies malformed input independently.

    def grade(self, source, out, role):
        raw = Path(source).read_bytes()
        if self.changed(raw):
            path = Path(out)
            path.mkdir(parents=True)
            (path/'candidate.json').write_bytes(raw)
            r = dict(schema='prefix-preservation-v1',evaluation_role=role,category='invalid_submission',
                     verification_complete=False,goal=GOAL,reward=None,source_sha256=sha256(raw).hexdigest(),
                     grader_sha256=sha(__file__))
            write_new(path/'result.json',r)
            return r
        return super().grade(source,out,role)

    def verify(self,evidence,rows,role):
        score = super().verify(evidence,rows,role)
        require(rows[:len(self.prefix)]==self.prefix,'Changed prefix')
        if role!='heldout' and len(rows)!=self.limit:
            score.update(reward=0,category='insufficient_detection')
        return score


def replay(grader,path,role,digest):
    artifact = path/'candidate.json'
    if not grader.changed(artifact.read_bytes()):
        return diagnostic(grader,path,role,digest)
    result = read(path/'result.json')
    require(result==dict(schema='prefix-preservation-v1',evaluation_role=role,category='invalid_submission',
                         verification_complete=False,goal=GOAL,reward=None,source_sha256=digest,
                         grader_sha256=sha(__file__)) and sha(artifact)==digest and not (path/'deployment.json').exists(),
            'Invalid rejection')
    return result


def material(label,create=False):
    groups,files,deps,z = lineage()
    design,proof = read(PLAN),read(PROOF)
    require(design['sources']==deps and proof['plan']==sha(PLAN) and set(proof['jobs'])==set(groups),
            'Changed extension basis')
    first,raw,prefix = groups[label]
    group, = [g for g in design['groups'] if g['selected']==first['trial_id']]
    require(group['source']==sha(raw) and group['extra']==len(witness(prefix))
            and group['effect']==list(signature(z['contract'],prefix)),'Wrong extension bound')
    jobs = proof['jobs'][label]
    require(len(jobs)==len(controls(prefix)),'Missing run')
    for (name,rows,y),job in zip(controls(prefix),jobs):
        source = raw.read_bytes() if name=='baseline' else json.dumps(rows).encode()
        require(job['case']==name and job['source_sha256']==sha256(source).hexdigest()
                and job['evaluation_role']=='terminal' and job['reward']==y and job['goal']==GOAL,
                'Different industrial job')
        if y is None:
            require(not job['verification_complete'] and job['category']=='invalid_submission','Missing scope check')
        else:
            require(job['verification_complete'] and job['compile_exit']==job['simulation_exit']==0
                    and job['checked']==6*len(rows)
                    and job['distinct_signatures']==len(set(signature(z['contract'],rows))),
                    'Unverified effect')
    require(jobs[3]['distinct_signatures']==jobs[1]['distinct_signatures']==5
            and jobs[2]['distinct_signatures']<5,'Weak controls')
    meta = dict(task_id='fifo_extend_'+label+'_v1',base_task_id=BASE,goal=GOAL,
                condition='append_'+label,deliverable='tests.json',gate_sha256=sha(PROOF))
    files['workspace/tests.json'] = raw.read_text()
    files['spec.md'] += """
## Preserve the original reproducer

The supplied first four rows already reproduce a full-exchange bug.
Retain all four in order and every integer, including unused pins. Append
the fewest possible rows to distinguish all five traces. Return the whole
array. A longer solution fails even when all five traces differ. You may
deliberately provoke errors on the correct checker after the prefix.
The separate undisclosed fault evaluation measures detection only.
"""
    files['task.json'] = json.dumps(meta,indent=2)+'\n'
    for path in (PLAN,PROOF):
        deps[str(path.relative_to(ROOT))] = sha(path)
    folder = ROOT/'tasks'/meta['task_id']
    if create:
        (folder/'workspace').mkdir(parents=True)
    for n,s in files.items():
        f = folder/n
        if create:
            with f.open('xb') as fp:
                fp.write(s.encode())
        require(f.read_bytes()==s.encode(),'Changed starting material')
        deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,files,deps,z


def bind(plan):
    label = plan['start_condition'].removeprefix('append_')
    meta,files,deps,z = material(label)
    trial, = plan['trials']
    require(plan['start_condition']==meta['condition'] and trial['task_id']==meta['task_id']
            and plan['runtime']==RUNNER and plan['feedback']=='category' and plan['goal']==GOAL
            and plan['base_task_id']==BASE and deps.items()<=plan['source_files'].items()
            and sha(plan['config'])==z['config_sha256'] and sha(plan['selector_file'])==z['reserved_commitment']
            and run_v4.unchanged(plan),'Extension mismatch')
    return Extension(z,json.loads(files['workspace/tests.json']),plan['config'],read(plan['selector_file'])['bit'])


def run(planfile, trial_id, out, sudo_password=None):
    g = bind(read(planfile))
    active = feedback.adapter(run_v4,g.c,GOAL,'category')
    active.graders = lambda key: (g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)

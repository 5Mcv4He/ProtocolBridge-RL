"""Let an agent reduce a real passing diagnostic probe while preserving isolation."""
from hashlib import sha256
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from scripts.exchange_reduction_v1 import deletion_only
from task_families.diagnostics_v1.bank import Grader
from task_families.diagnostics_v3.reduction import Reducer, replay
from .exhaust import (HOME, ROOT, GOAL, PLAN, REPORT, parent, controls, parse, read, require, sha,
                      eligible, expected, subsequences)

RUNNER = 'task_families.probe_reduction_v1.task'
GATE = HOME/'trim-plan.json'
PROOF = HOME/'trim.json'


def select():
    """One representative per fault set. Prefer fewer optimal masks, then more distractors."""
    groups = {}
    for eid in eligible():
        z,_,_,_,_,seq = parent(eid)
        sig = controls(z['contract'])
        stats = expected(z['contract'],seq)
        groups.setdefault(sig,[]).append((len(stats['minimum_masks']),-len(seq),eid))
    return sorted(min(group)[-1] for group in groups.values())


class Trim(Reducer):
    def __init__(self, z, initial, config, selector):
        Grader.__init__(self,z['contract'],GOAL,config,selector)
        self.initial = initial
        self.limit = expected(self.c,initial)['minimum']
        self.transport = feedback.ShortJob(config)
        self.sources['task_families/probe_reduction_v1/task.py'] = sha(__file__)
        self.sources['task_families/diagnostics_v3/reduction.py'] = sha(ROOT/'task_families/diagnostics_v3/reduction.py')
        self.sources['scripts/exchange_reduction_v1.py'] = sha(ROOT/'scripts/exchange_reduction_v1.py')
        self.sources['task_families/probe_reduction_v1/exhaust.py'] = sha(ROOT/'task_families/probe_reduction_v1/exhaust.py')

    def rejection(self,raw,role):
        require(role in ('terminal','public','heldout'),'Unexpected role')
        try:
            seq = parse(self.c,raw)
        except ValueError:
            return None
        if not deletion_only(self.initial,seq):
            return dict(schema='probe-subsequence-v1',evaluation_role=role,verification_complete=False,
                        category='invalid_submission',goal=GOAL,reward=None,grader_sha256=sha(__file__),
                        source_sha256=sha256(raw).hexdigest())

    def verify(self,evidence,rows,role):
        verdict = super().verify(evidence,rows,role)
        require(deletion_only(self.initial,rows),'Edited submitted rows')
        if role!='heldout' and len(rows)!=self.limit:
            verdict.update(reward=0,category='insufficient_detection')
        return verdict


def cases(eid):
    z,_,_,_,src,seq = parent(eid)
    hit = expected(z['contract'],seq)
    best = hit['minimum_masks']
    reject = next(s for mask,s in subsequences(seq) if len(s)==hit['minimum'] and mask not in best)
    accept = next(s for mask,s in subsequences(seq) if mask==best[0])
    require(len(set(map(tuple,seq)))==len(seq) and len(seq)>hit['minimum'],'Degenerate probe')
    return [('long',src.read_bytes(),0),('miss',json.dumps(reject).encode(),0),
            ('short',json.dumps(accept).encode(),1),('reverse',json.dumps(seq[::-1]).encode(),None)]


def plan():
    deps = {}
    items = {}
    for eid in select():
        z,_,_,sources,_,seq = parent(eid)
        deps.update(sources)
        items[eid] = [dict(case=k,source=sha256(raw).hexdigest(),reward=y) for k,raw,y in cases(eid)]
    for path in (Path(__file__).resolve(),PLAN,ROOT/'scripts/exchange_reduction_v1.py',
                 ROOT/'task_families/diagnostics_v3/reduction.py',ROOT/'scripts/diagnostic_replay_v1.py'):
        deps[str(path.relative_to(ROOT))] = sha(path)
    return dict(sources=deps,tests=items,max_builds=3*len(items),max_simulations=3*len(items),model_starts=0,
                window=sha(HOME/'window.json'),
                scope='One per observed fault set, fewest optimum masks then longest initial then lexical. '
                      'Require all masks checked on RTL. Independently recompile long, miss and minimum. '
                      'Reject reordering before simulation. No inherited model reward.')


def challenge(eid):
    z,meta,files,deps,src,seq = parent(eid)
    item = read(PLAN)['jobs'][eid]
    proof = read(REPORT)
    row = proof['jobs'][eid]
    require(proof['plan']==row['plan']==sha(PLAN) and row['episode']==eid and row['source']==sha(src)
            and row['bank']==item['bank'] and item['dependencies']==deps
            and item['expected']==expected(z['contract'],seq) and item['expected'].items()<=row.items()
            and row['observed']==len(seq)*2**(len(seq)-1)*(2+len(controls(z['contract'])))
            and row['compile_exit']==row['simulation_exit']==0,'Unverified minimum')
    return z,meta,files,deps,src,seq


def material(eid,create=False):
    design, proof = read(GATE), read(PROOF)
    require(design==plan() and proof['plan']==sha(GATE) and proof['subsets']==sha(REPORT)
            and proof['jobs'].keys()==design['tests'].keys(), 'Different challenge')
    z,source,files,deps,src,seq = challenge(eid)
    jobs = proof['jobs'][eid]
    width = 2+len(controls(z['contract']))
    require(len(jobs)==4 and len({v['evidence_sha256'] for v in jobs[:3]})==3,'Repeated evidence')
    for (case,raw,y),record in zip(cases(eid),jobs):
        require(record['case']==case and record['source_sha256']==sha256(raw).hexdigest()
                and record['goal']==GOAL and record['evaluation_role']=='terminal'
                and record['verification_complete']==(y is not None) and record['reward']==y,'Different probe')
        if y is None:
            require(record['category']=='invalid_submission' and 'compile_exit' not in record,'Scope bypass')
        else:
            require(record['compile_exit']==record['simulation_exit']==0
                    and record['checked']==width*len(json.loads(raw))
                    and (record['distinct_signatures']==width-1)==(case!='miss'),'Missing functional control')
    meta = dict(task_id='trim_'+source['base_task_id'],base_task_id=source['base_task_id'],condition='trim',
                goal=GOAL,origin=eid,gate_sha256=sha(PROOF),deliverable='tests.json')
    files['workspace/tests.json'] = src.read_text()
    files['task.json'] = json.dumps(meta,indent=2)+'\n'
    files['spec.md'] += """
## Minimize this existing diagnostic

The original array separates all the listed devices but has redundant rows.
Only delete whole rows. Preserve order and every integer in the rows you keep.
Find the shortest nonempty subsequence that still separates all devices.
Reset once at the start and execute the remaining rows in order.
A longer diagnostic fails even if it separates all devices. The independent
additional defect is evaluated separately for detection only.
"""
    deps.update(design['sources'])
    folder = ROOT/'tasks'/meta['task_id']
    if create:
        (folder/'workspace').mkdir(parents=True)
    for n,s in files.items():
        path = folder/n
        if create:
            with path.open('xb') as f:
                f.write(s.encode())
        require(path.read_bytes()==s.encode(),'Wrong task material')
        deps[str(path.relative_to(ROOT))] = sha(path)
    for path in [GATE,REPORT,PROOF]:
        deps[str(path.relative_to(ROOT))] = sha(path)
    return meta,files,deps,z


def bind(plan):
    trial, = plan['trials']
    eid, = [i for i in read(GATE)['tests'] if parent(i)[1]['base_task_id']==plan['base_task_id']]
    meta,files,deps,z = material(eid)
    require(trial['task_id']==meta['task_id'] and plan['runtime']==RUNNER and plan['start_condition']=='trim'
            and plan['goal']==GOAL and plan['feedback']=='category' and deps.items()<=plan['source_files'].items()
            and sha(plan['config'])==z['config_sha256'] and sha(plan['selector_file'])==z['reserved_commitment']
            and run_v4.unchanged(plan),'Different probe activity')
    return Trim(z,json.loads(files['workspace/tests.json']),plan['config'],read(plan['selector_file'])['bit'])


def run(planfile,trial_id,out,sudo_password=None):
    g = bind(read(planfile))
    active = feedback.adapter(run_v4,g.c,GOAL,'category')
    active.graders = lambda key: (g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)

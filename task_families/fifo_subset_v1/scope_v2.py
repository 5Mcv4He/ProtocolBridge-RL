"""Correct the goal of out-of-scope rejections without changing any measured pin verdict."""
from hashlib import sha256
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from . import task as old, acceptance
from .task import GOALS, parent, sweep, sha, read, require, replay, PROOF, ROOT, HOME

RUNNER = __name__
SDK = HOME/'fifo-subset-sdk-v2'
REVISION = HOME/'fifo-scope-plan.json'


class Reduction(old.Reduction):
    def rejection(self, raw, role):
        r = super().rejection(raw, role)
        if r is not None:
            return dict(r, schema='fifo-subsequence-scope-v2', goal=self.goal, grader_sha256=sha(__file__))


def design():
    return dict(source=sha(__file__), original=sha(old.PLAN), sweep=sha(sweep.PROOF),
                rejected_before=['detect/reverse','detect/edit'], roles=['public','terminal','heldout'],
                scope='Replay eight immutable VCS controls. Reissue all scope violations locally. '
                      'Only goal attribution, schema and rejection source may change. Six fresh SDK builds '
                      'within the original allowance. No inference.')


def execute(config, selector, out):
    old.confirmed()
    require(read(REVISION)==design(), 'Changed scope correction')
    proof = dict(plan=sha(old.PLAN),scan=sha(sweep.PROOF),revision=sha(REVISION),jobs={},prior={},scope={})
    for goal in GOALS:
        z,_,_,_,seq = parent(goal)
        require(sha(config)==z['config_sha256'] and sha(selector)==z['reserved_commitment'],'Wrong inputs')
        args = goal,z,seq,config,read(selector)['bit']
        original, current = old.Reduction(*args), Reduction(*args)
        proof['jobs'][goal] = {}
        for name,raw,want in old.cases(goal):
            path = out/goal/name
            digest = sha256(raw).hexdigest()
            previous = replay(original,path,'terminal',digest)
            if want is not None:
                job = replay(current,path,'terminal',digest)
                require(job==previous,'Changed measured result')
            else:
                key = goal+'/'+name
                proof['prior'][key] = previous
                proof['scope'][key] = {}
                for role in design()['roles']:
                    dest = out.parent/'scope-v2'/goal/name/role
                    src = path.with_suffix('.json')
                    require(sha(src)==digest,'Changed stimulus')
                    if not dest.exists():
                        current.grade(src,dest,role)
                    result = replay(current,dest,role,digest)
                    require(result==dict(previous,evaluation_role=role,goal=goal,
                                         schema='fifo-subsequence-scope-v2',grader_sha256=sha(__file__)),
                            'Changed scope verdict')
                    proof['scope'][key][role] = result
                job = proof['scope'][key]['terminal']
            proof['jobs'][goal][name] = job
    qualify(proof)
    return proof


def qualify(proof):
    old.qualify(proof)
    require(read(REVISION)==design() and proof['revision']==sha(REVISION),'Stale revision')
    failures = []
    keys = set()
    for goal in GOALS:
        for name,raw,want in old.cases(goal):
            if want is not None:
                continue
            key = goal+'/'+name
            keys.add(key)
            prior = proof['prior'][key]
            if prior['goal']!=goal:
                failures.append(key)
            require(prior==dict(schema='probe-subsequence-v1',evaluation_role='terminal',
                                verification_complete=False,category='invalid_submission',goal='isolate',
                                reward=None,grader_sha256=sha(old.Trim.rejection.__code__.co_filename),
                                source_sha256=sha256(raw).hexdigest()),'Unbound initial rejection')
            require(proof['scope'][key]=={
                role:dict(prior,evaluation_role=role,goal=goal,schema='fifo-subsequence-scope-v2',
                          grader_sha256=sha(__file__)) for role in design()['roles']}
                and proof['scope'][key]['terminal']==proof['jobs'][goal][name],'Misattributed rejection')
    require(failures==design()['rejected_before'] and keys==set(proof['scope'])==set(proof['prior']),
            'Wrong counterexample inventory')


def material(goal,create=False):
    qualify(read(PROOF))
    meta,files,deps,z = old.material(goal,create)
    for f in (REVISION,Path(__file__).resolve()):
        deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,files,deps,z


def eligible(goal):
    meta,_,deps,_ = material(goal)
    path = SDK/(goal+'.json')
    row = read(path)
    acceptance.validate(goal,meta,row)
    require(row['jobs'][1]==read(PROOF)['scope'][goal+'/edit']['public'],'Incorrect SDK rejection')
    deps[str(path.relative_to(ROOT))] = sha(path)
    return meta,deps


def bind(z):
    goal = z['goal']
    _,_,deps,design = material(goal)
    require(z['runtime']==RUNNER and deps.items()<=z['source_files'].items(),'Unknown deletion revision')
    old.bind(dict(z,runtime=old.RUNNER))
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

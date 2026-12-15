"""Version 2 restricted grading. Require independent handoff pins AND the full original campaign."""
from pathlib import Path
import time
from environment.ahb_admission_v1 import write_new
from . import grade as original, handoff
from .source import allowed, require, read, sha


def combine(digest, role, pins, campaign):
    result = dict(schema='historical-repair-v2',source_sha256=digest,goal='bad_strobe',evaluation_role=role,
                  verification_complete=False,category='invalid_submission',reward=None)
    if pins is None:
        require(campaign is None,'Unexpected campaign')
        return result
    require(pins['role']==role and pins['source']==digest and bool(pins['reward'])==(campaign is not None),
            'Incomplete or unbound handoff')
    result.update(handoff=pins, compile_seconds=pins['compile_seconds'],simulation_seconds=pins['simulation_seconds'],
                  verification_complete=True, reward=0,category='transaction_functional_error',compile_calls=1,
                  simulation_calls=1)
    if campaign is not None:
        require(campaign['source_sha256']==digest and campaign['evaluation_role']==role
                and campaign['verification_complete'] and campaign['reward'] in (0,1),'Missing campaign')
        result.update(campaign=campaign,category=campaign['category'],reward=campaign['reward'],compile_calls=2,
                      simulation_calls=1+campaign['cases'],
                      compile_seconds=pins['compile_seconds']+campaign['compile_seconds'],
                      simulation_seconds=pins['simulation_seconds']+campaign['simulation_seconds'],
                      time_basis='pin_job_and_campaign_intervals_including_transfer')
    return result


class Grader:
    goal = 'bad_strobe'

    def __init__(self, plan):
        self.config = plan['config']
        self.seeds = read(plan['selector_file'])
        self.legacy = original.Historical(plan['snapshot'],plan['legacy_config'],self.seeds,self.goal)

    def grade(self, source, out, role):
        start = time.monotonic()
        out = Path(out)
        out.mkdir(parents=True)
        raw = Path(source).read_bytes()
        candidate = out/'bridge.sv'
        candidate.write_bytes(raw)
        digest = sha(candidate)
        pins = campaign = None
        if allowed(self.goal,raw):
            pins = handoff.evaluate(raw,self.config,out/'pins',role,self.seeds,launch=True)
            if pins['reward']:
                campaign = self.legacy.grade(candidate,out/'original',role)
        result = combine(digest,role,pins,campaign)
        require(digest==sha(source)==sha(candidate),'Submission changed')
        result.update(wall_seconds=time.monotonic()-start)
        write_new(out/'result.json',result)
        return result


def replay(grader,path,role,digest):
    file = path/'bridge.sv'
    raw = file.read_bytes()
    require(sha(file)==digest,'Wrong candidate')
    pins = campaign = None
    if allowed(grader.goal,raw):
        pins = handoff.evaluate(raw,grader.config,path/'pins',role,grader.seeds)
        if pins['reward']:
            campaign = original.replay(grader.legacy,path/'original',role,digest)
    require((path/'pins').exists()==(pins is not None) and (path/'original').exists()==(campaign is not None),
            'Alternative grade found')
    actual = read(path/'result.json')
    require(actual==dict(combine(digest,role,pins,campaign),wall_seconds=actual['wall_seconds'])
            and actual['wall_seconds']>=0,'Different combined result')
    return actual

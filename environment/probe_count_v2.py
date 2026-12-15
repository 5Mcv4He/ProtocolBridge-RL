"""Public sequence counts, with read and refusal observations preserved."""
from pathlib import Path

from . import probe_count_v1 as old

SOURCE = 'environment/probe_count_v2.py'
RUNNER = 'environment.probe_count_v2'


class CountSession(old.CountSession):
    def handle(self,action):
        self.public = None
        obs = old.Base.handle(self,action)
        if obs.get('status') in ('PASS','FAIL'):
            obs.update(old.project(self.public,obs['source_sha256']))
            old.save(self.out/'trace.json',self.trace)
        return obs


def adapter(module, plan):
    if (plan['runtime']!=RUNNER or plan['probe_goal']!='isolate'
            or not {old.SOURCE,SOURCE} <= set(plan['source_files'])
            or plan['feedback'] not in ('category','count')):
        raise ValueError('Unqualified condition')
    spec = old.spec_from_file_location(module.__name__+'_diagnostic2',module.__file__)
    active = old.module_from_spec(spec)
    spec.loader.exec_module(active)
    if plan['feedback']=='count':
        active.Session = CountSession
    return active


def run(planfile,trial_id,out,sudo_password=None):
    plan = old.bank.read(planfile)
    grader = old.bank.bind(plan)
    active = adapter(old.bank.run_v4,plan)
    active.graders = lambda key: (grader.grade,lambda source,dest:grader.grade(source,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    plan = old.bank.read(Path(folder)/'freeze.json')
    old.bank.bind(plan)
    return adapter(old.historical,plan).check(folder)

"""Same APB isolation task, with one optional public-only diagnostic."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from environment.artifact_task.session_v4 import Session as Base, save
from scripts import check_native_replay_v4 as historical
from task_families.register_probes_v1 import generate as bank

SOURCE = 'environment/probe_count_v1.py'
RUNNER = 'environment.probe_count_v1'


def project(value, source):
    n = value.get('distinct_signatures')
    if (value.get('schema')!='apb-probes-grade-v1' or value.get('evaluation_role')!='public'
            or value.get('goal')!='isolate' or value.get('source_sha256')!=source
            or value.get('verification_complete') is not True
            or type(n) is not int or not 1<=n<=5 or value.get('reward')!=int(n==5)):
        raise ValueError('Unverified diagnostic')
    return {'distinct_readback_sequences':n}


class CountSession(Base):
    def __init__(self,task,work,out,grader,max_actions=20,max_tests=4):
        def capture(source,dest,role):
            result = grader(source,dest,role)
            if role=='public':
                self.public = result
            return result
        super().__init__(task,work,out,capture,max_actions,max_tests)

    def handle(self,action):
        self.public = None
        obs = super().handle(action)
        if obs['status'] in ('PASS','FAIL'):
            obs.update(project(self.public,obs['source_sha256']))
            save(self.out/'trace.json',self.trace)
        return obs


def adapter(module, plan):
    if (plan['runtime']!=RUNNER or plan['probe_goal']!='isolate'
            or SOURCE not in plan['source_files'] or plan['feedback'] not in ('category','count')):
        raise ValueError('Unqualified condition')
    spec = spec_from_file_location(module.__name__+'_diagnostic',module.__file__)
    active = module_from_spec(spec)
    spec.loader.exec_module(active)
    if plan['feedback']=='count':
        active.Session = CountSession
    return active


def run(planfile,trial_id,out,sudo_password=None):
    plan = bank.read(planfile)
    grader = bank.bind(plan)
    active = adapter(bank.run_v4,plan)
    active.graders = lambda key: (grader.grade,lambda source,dest:grader.grade(source,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    plan = bank.read(Path(folder)/'freeze.json')
    bank.bind(plan)
    return adapter(historical,plan).check(folder)

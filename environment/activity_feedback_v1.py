"""Opt-in, candidate-bound diagnostics for public tests only."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import shlex

from environment.artifact_task.session_v4 import Session, save
from environment.diagnostic_input_v1 import hint
from environment.frozen_eda_job_v1 import Transport
from scripts import check_native_replay_v4
from task_families.diagnostics_v1 import generate as old
from task_families.diagnostics_v1.objects import parse, predict, sha, read
from task_families.repair_conditions_v2 import require

RUNNER='environment.activity_feedback_v1'
SOURCE='environment/activity_feedback_v1.py'


class ShortJob(Transport):
    """Observe the same durable state before entering the slower recovery loop."""
    def collect(self,out,artifacts,identity,max_wait=1250):
        folder=read(Path(out)/'deployment.json')['release']
        require(folder.startswith(self.cfg['remote_root']+'/engineering-job-'),'Bad job root')
        self.remote('cd '+shlex.quote(folder)+' && python3 -c '+shlex.quote(
            "import json,time\nfor i in range(20):\n"
            " if json.load(open('.jobs/grade/state.json'))['status']=='finished':break\n"
            " time.sleep(0.2)"))
        return super().collect(out,artifacts,identity,max_wait)


def diagnostic(c,goal,raw,r):
    from hashlib import sha256
    require(r['source_sha256']==sha256(raw).hexdigest() and r['evaluation_role']=='public'
            and r['goal']==goal and r['schema']=='diagnostic-grade-v1','Not a matching public receipt')
    if r['category']=='invalid_submission':
        return hint(c,raw,r)
    if goal!='shortest_exchange' or r['category']!='insufficient_detection':
        return None
    rows=parse(c,raw)
    legal=predict(c,rows,'direct')
    rejects=predict(c,rows,'reject_full_exchange')
    require(r['verification_complete'] and r['reward']==0 and r['checked']==len(rows)*6
            and r['simulation_exit']==r['compile_exit']==0,'Incomplete observation')
    return dict(format_valid=True,correct_checker_accepts=not any(legal),
                target_diverged=legal!=rejects,length=len(rows),minimum_length_met=len(rows)==c['depth']+1)


def adapter(module,c,goal,arm):
    require(arm in ('category','constraints'),'Invalid arm')
    spec=spec_from_file_location(module.__name__+'_activity',module.__file__)
    active=module_from_spec(spec)
    spec.loader.exec_module(active)

    class PublicSession(Session):
        def __init__(self,task,work,out,grader,max_actions=20,max_tests=4):
            def capture(file,dest,role):
                result=grader(file,dest,role)
                if role=='public':
                    self.receipt=result
                return result
            super().__init__(task,work,out,capture,max_actions,max_tests)

        def handle(self,action):
            self.receipt=None
            obs=super().handle(action)
            if obs.get('status') in ('INVALID','FAIL'):
                message=diagnostic(c,goal,(self.work/self.filename).read_bytes(),self.receipt)
                if message:
                    obs['input_check']=message
                    save(self.out/'trace.json',self.trace)
            return obs

    if arm=='constraints':
        active.Session=PublicSession
    return active


def bind(plan):
    require(plan['runtime']==RUNNER and {SOURCE,'environment/diagnostic_input_v1.py'}<=plan['source_files'].keys(),
            'Unqualified adapter')
    grader=old.bind(dict(plan,runtime=old.RUNNER))
    grader.transport=ShortJob(plan['config'])
    return grader


def run(planfile,trial_id,out,sudo_password=None):
    plan=read(planfile)
    g=bind(plan)
    instance=adapter(old.run_v4,g.c,g.goal,plan['feedback'])
    instance.graders=lambda key:(g.grade,lambda source,dest:g.grade(source,dest,'heldout'))
    return instance.run(planfile,trial_id,out,sudo_password)


def check(folder):
    plan=read(Path(folder)/'freeze.json')
    g=bind(plan)
    return adapter(check_native_replay_v4,g.c,g.goal,plan['feedback']).check(folder)

"""Run or replay a fixed diagnostic bank. Optionally compare separate builds with the same scenarios."""
import argparse
from pathlib import Path

from environment.ahb_admission_v1 import write_new
from environment.activity_feedback_v1 import ShortJob
from scripts.diagnostic_replay_v1 import replay
from task_families.diagnostics_v1.bank import Grader
from task_families.diagnostics_v2.batch import execute, qualify, read, require, schedule, sha, suite


def gate(freeze,config,secret,work,launch=False,preflight=None):
    z=read(freeze)
    receipt=dict(plan_sha256=sha(freeze))
    for key in ('fixed','reserved'):
        dest=work/key
        if launch and preflight:
            preflight()
        receipt[key]=execute(z,config,secret,dest,key=='reserved',launch)
    qualify(z,receipt)
    return receipt


def trace(file):
    return [s for s in file.read_text().splitlines() if s.startswith('PB_')]


def compare(freeze,config,secret,work,launch=False,preflight=None):
    receipt=gate(freeze,config,secret,work)
    c=read(freeze)['contract']
    bit=read(secret)['bit']
    cases,_,_=suite(c,bit,False)
    reports=[]
    for i,(k,g,y) in enumerate(schedule(c,False)):
        role,rows=cases[k]
        grader=Grader(c,g,config,bit)
        grader.transport=ShortJob(config)
        name='sim%d'%i
        target=work/'separate'/name
        file=target.with_suffix('.json')
        if launch:
            if preflight:
                preflight()
            write_new(file,rows)
            grader.grade(file,target,role)
        require(read(file)==rows,'Different challenge input')
        job=replay(grader,target,role,sha(file))
        ref=receipt['fixed']['jobs'][i]
        require(job['reward']==y and all(job[j]==ref[j] for j in
                ('checked','category','detected','distinct_signatures','verification_complete'))
                and trace(target/'evidence/grade/simulation.log')==
                    trace(work/'fixed/evidence/grade'/(name+'.log')),'Different observation or verdict')
        reports.append(dict(step=name,trace_match=True,**job))
    return dict(plan_sha256=sha(freeze),batch_sha256=receipt['fixed']['evidence_sha256'],jobs=reports)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('freeze','config','secret','work','output'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--execute',action='store_true',help='Run new VCS jobs only in fresh destinations')
    parser.add_argument('--compare',action='store_true',help='Compare individual builds to completed qualification')
    a=parser.parse_args()
    require(not a.output.exists(),'Receipt exists')
    write_new(a.output,(compare if a.compare else gate)(a.freeze,a.config,a.secret,a.work,a.execute))

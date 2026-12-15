"""Trusted UART gate replay or fresh execution using separately held stimulus files."""
import argparse
from pathlib import Path

from environment.ahb_admission_v1 import write_new
from verification_resources.uart_active_v1.bank import Grader, require, read, sha, sources, parse


def gate(plan,config,vip_config,work,execute=False):
    z=read(plan)
    require(z['sources']==sources() and sha(config)==z['config_sha256']
            and sha(vip_config)==z['vip_config_sha256'],'Unqualified deployment')
    grader=Grader(config,vip_config)
    jobs=[]
    for index,challenge in enumerate(z['expected']):
        folder=work/str(index)
        source=folder.with_suffix('.json')
        role=challenge['role']
        require(sha(source)==challenge['source_sha256'],'Wrong qualification input')
        if execute:
            grader.grade(source,folder,role)
        r=read(folder/'result.json')
        require(r['goal']==grader.goal and r['evaluation_role']==role
                and challenge['reward']==r['reward'] and sha(source)==r['source_sha256']
                ==sha(folder/'candidate.json'),'Wrong result')
        try:
            parse(source.read_bytes())
        except ValueError:
            require(r['category']=='invalid_submission' and r['reward'] is None
                    and not r['verification_complete'] and not (folder/'deployment.json').exists(),
                    'Invalid input received credit')
        else:
            derived=grader.verify(folder,role,source.read_bytes())
            require(all(r[k]==v for k,v in derived.items()),'Inconsistent evidence')
        jobs.append(r)
    require([r['reward'] for r in jobs]==[1,0,1,0,None] and all(jobs[1]['hits'])
            and not jobs[1]['joint'] and jobs[0]['periods'] and jobs[2]['periods']
            and min(jobs[2]['periods'])>max(jobs[0]['periods']),'No interaction or timing challenge')
    return dict(plan_sha256=sha(plan),jobs=jobs)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('plan','config','vip_config','work','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--execute',action='store_true',help='Launch fresh VCS jobs in an authorized deployment')
    args=vars(p.parse_args())
    dest=args.pop('output')
    require(not dest.exists(),'Refusing to overwrite receipt')
    write_new(dest,gate(**args))

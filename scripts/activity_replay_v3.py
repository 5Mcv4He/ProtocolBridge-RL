"""Recheck solver delivery and role-specific EDA archives in trusted storage."""
from pathlib import Path

from environment.native_tools.package_batch import evidence_files
from scripts.diagnostic_replay_v1 import replay
from task_families.diagnostics_v2 import pool as previous
from task_families.serial_assertions_v1 import task as serial
from task_families.serial_assertions_v2 import task as grouped
from task_families.spmi_scoreboard_v1 import task as scoreboard
from task_families.legacy_repair_v1 import task as legacy
from task_families.bridge_sites_v1 import task as sites
from task_families.fifo_extension_v1 import task as extension
from task_families.probe_reduction_v1 import task as trim
from task_families.diagnostics_v3 import pool, reduction, feedback
from task_families.diagnostics_v3.pool import read, require, sha


def review(root):
    root=Path(root)
    plan=read(root/'freeze.json')
    result=read(root/'result.json')
    seal=read(root/'completion.json')
    require(sha(root/'freeze.json')==seal['plan_sha256']==result['plan_sha256']
            and sha(root/'result.json')==seal['result_sha256'] and result['solver_stop_confirmed']
            and result['frozen_sources_unchanged'] and seal['evidence_files']==evidence_files(root),
            'Unverified completion')
    engine={x.RUNNER:x for x in (previous, pool, reduction, serial, feedback, grouped, legacy, scoreboard, sites, extension, trim)}[plan['runtime']]
    grader=engine.bind(plan)
    require(engine.check(root)['accepted'],'Native replay failed')
    check=getattr(engine, 'replay', replay)
    session=root/'session'
    jobs=[]
    for event in read(session/'trace.json'):
        if not event['executed'] or event['action'].get('tool')!='test':
            continue
        path=session/('public-%02d'%event['action_index'])
        obs=event['observation']
        item=check(grader,path,'public',obs['source_sha256'])
        require(item['category']==obs['category'],'Feedback mismatch')
        jobs.append(item)
    require(len(jobs)==result['public_test_calls'],'Incomplete public replay')
    independent=None
    if result['submitted']:
        h=sha(session/'submission'/read(session/'session.json')['deliverable'])
        for role,path,file,key in [('terminal',session/'terminal','terminal.json','terminal'),
                                   ('heldout',root/'reserved-evaluation','reserved-evaluation.json','reserved_evaluation')]:
            item=check(grader,path,role,h)
            require(item==read(root/file)==result[key],'Changed evaluation')
            if role=='terminal':
                jobs.append(item)
            else:
                independent=item
    return jobs,independent


if __name__=='__main__':
    import sys
    for folder in sys.argv[1:]:
        jobs,reserved=review(folder)
        print(Path(folder).name,len(jobs),reserved is not None)

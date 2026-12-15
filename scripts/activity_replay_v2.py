"""Recheck solver delivery and role-specific EDA archives in trusted storage."""
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools.package_batch import evidence_files
from scripts.diagnostic_replay_v1 import replay
from task_families.diagnostics_v2 import pool
from task_families.repair_conditions_v2 import require
from verification_resources.uart_active_v1 import task as uart
from verification_resources.uart_active_v1.bank import read, sha, parse


def serial(grader,path,role,digest):
    record=read(path/'result.json')
    src=path/'candidate.json'
    require(record['source_sha256']==digest==sha(src) and record['evaluation_role']==role
            and record['schema']=='uart-active-v1' and record['goal']==grader.goal,'Wrong serial candidate')
    try:
        parse(src.read_bytes())
    except ValueError:
        require(record['category']=='invalid_submission' and not record['verification_complete']
                and record['reward'] is None and not (path/'deployment.json').exists(),'Invalid credit')
        return record
    actual=grader.verify(path,role,src.read_bytes())
    require(all(record[k]==v for k,v in actual.items()),'UART recomputation differs')
    return record


def review(root):
    root=Path(root)
    plan=read(root/'freeze.json')
    result=read(root/'result.json')
    seal=read(root/'completion.json')
    require(sha(root/'freeze.json')==seal['plan_sha256']==result['plan_sha256']
            and sha(root/'result.json')==seal['result_sha256'] and result['solver_stop_confirmed']
            and result['frozen_sources_unchanged'] and seal['evidence_files']==evidence_files(root),
            'Unverified completion')
    engine={x.RUNNER:x for x in (feedback,pool,uart)}[plan['runtime']]
    grader=engine.bind(plan)
    require(engine.check(root)['accepted'],'Native replay failed')
    check=serial if engine is uart else replay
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

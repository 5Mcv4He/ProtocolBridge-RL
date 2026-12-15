"""Replay native decisions and bind exported feedback to the original VCS jobs."""
from importlib import import_module
from pathlib import Path

from environment.ahb_banked_admission_v1 import archive_check
from environment.native_tools.package_batch import evidence_files
from scripts.check_native_replay_v4 import check
from task_families.diagnostics_v1 import generate, bank
from task_families.register_probes_v1 import generate as previous
from task_families.register_probes_v1.bank import JOB, FILES, sha, read
from task_families.repair_conditions_v2 import require


def replay(grader, path, role, digest):
    record = read(path/'result.json')
    raw = path/'candidate.json'
    cross = isinstance(grader,bank.Grader)
    require(record['source_sha256']==digest==sha(raw) and record['evaluation_role']==role
            and record['goal']==grader.goal and record['grader_sha256']==sha(
                bank.__file__ if cross else previous.ROOT/'task_families/register_probes_v1/bank.py'),
            'Unbound candidate, grader or role')
    try:
        rows = bank.parse(grader.c,raw.read_bytes()) if cross else previous.parse(raw.read_bytes())
    except ValueError:
        require(record['category']=='invalid_submission' and record['reward'] is None
                and not record['verification_complete'] and not (path/'deployment.json').exists(),
                'Invalid submission received credit')
        return record
    root=path/'evidence'
    request=read(root/'request.json')
    identity=dict(goal=grader.goal,role=role,source_sha256=digest,sources=grader.sources,
                  input_sha256=sha(root/'bank.sv'))
    if cross:
        identity['base_task_id']=grader.c['task_id']
    require(archive_check(path)=={str(f.relative_to(root)) for f in root.rglob('*') if f.is_file()}
            and record['evidence_sha256']==sha(path/'evidence.tgz') and sha(root/'candidate.json')==digest
            and record['input_sha256']==identity['input_sha256']
            and read(path/'job.json')['exit_code']==0 and request==read(path/'deployment.json')['request']
            and request['module']==JOB and request['args']==[] and request['identity']==identity
            and request['files']=={n:sha(root/n) for n in [*FILES,'bank.sv','candidate.json','config.json']}
            and all(sha(root/n)==sha(bank.ROOT/n) for n in FILES), 'Unverified job')
    derived=grader.verify(root,rows,role)
    require(all(record[k]==v for k,v in derived.items()), 'Changed grade')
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
    if plan['runtime']==generate.RUNNER:
        grader=generate.bind(plan)
        accepted=check(root)
    elif plan['runtime'] in ('environment.probe_count_v1','environment.probe_count_v2'):
        grader=previous.bind(plan)
        accepted=import_module(plan['runtime']).check(root)
    else:
        raise ValueError('Unknown version')
    require(accepted['accepted'],'Native replay failed')
    session=root/'session'
    jobs=[]
    for event in read(session/'trace.json'):
        if not event['executed'] or event['action'].get('tool')!='test':
            continue
        path=session/('public-%02d'%event['action_index'])
        obs=event['observation']
        item=replay(grader,path,'public',obs['source_sha256'])
        require(item['category']==obs['category'],'Feedback mismatch')
        jobs.append(item)
    require(len(jobs)==result['public_test_calls'],'Incomplete public replay')
    independent=None
    if result['submitted']:
        h=sha(session/'submission/tests.json')
        for role,path,file,key in [('terminal',session/'terminal','terminal.json','terminal'),
                                   ('heldout',root/'reserved-evaluation','reserved-evaluation.json','reserved_evaluation')]:
            item=replay(grader,path,role,h)
            require(item==read(root/file)==result[key],'Changed evaluation')
            if role=='terminal':
                jobs.append(item)
            else:
                independent=item
    return jobs,independent

"""Opt-in adapters for qualified activities. Keep the original default and task count."""
from pathlib import Path
from scripts import activity_pool_v3 as prior
from task_families.fifo_extension_v1 import observed as fifo
from task_families.probe_reduction_v1 import observed as trim
from task_families.spmi_scoreboard_v2 import profile
from task_families.diagnostics_v3.pool import HOME as PREVIOUS, require, read, sha

HOME = PREVIOUS.parent/'activity-v4'
catalog = prior.catalog
PROFILES = {fifo.RUNNER:(fifo,fifo.task,'M/alarms.json'),trim.RUNNER:(trim,trim.task,'T/trim.json'),
            profile.RUNNER:(profile,profile.old,'comparison.json')}


def _resolve(plan, rows):
    if plan['runtime'] not in PROFILES:
        return prior._resolve(plan,rows)
    engine,base,evidence = PROFILES[plan['runtime']]
    trial, = plan['trials']
    path = HOME/evidence
    require(plan['source_files']['experiments/activity-v4/'+evidence]==sha(path),
            'Changed profile qualification')
    if engine in (fifo,trim):
        proof = read(path)
        require(proof['rows'] and proof['observer']==sha(engine.__file__)
                and proof['results']==sha(path.parent/'results.json'),'Ineligible public feedback')
    legacy,trial_id = prior._resolve(dict(plan,runtime=base.RUNNER,feedback='category'),rows)
    require(legacy is base and trial_id==trial['trial_id'],'Wrong parent')
    engine.bind(plan)
    return engine,trial_id


def run(path,out,sudo_password=None):
    engine,eid = _resolve(read(path),catalog())
    return engine.run(path,eid,out,sudo_password)


def review(root):
    root = Path(root)
    plan = read(root/'freeze.json')
    if plan['runtime'] not in PROFILES:
        return prior.review(root)
    engine = PROFILES[plan['runtime']][0]
    return replay(root,plan,engine)


def replay(root,plan,engine):
    from environment.native_tools.package_batch import evidence_files
    result = read(root/'result.json')
    seal = read(root/'completion.json')
    require(sha(root/'freeze.json')==seal['plan_sha256']==result['plan_sha256']
            and sha(root/'result.json')==seal['result_sha256'] and result['solver_stop_confirmed']
            and result['frozen_sources_unchanged'] and seal['evidence_files']==evidence_files(root),
            'Unverified completion')
    grader = engine.bind(plan)
    require(engine.check(root)['accepted'],'Native replay failed')
    session = root/'session'
    jobs = []
    for event in read(session/'trace.json'):
        if event['executed'] and event['action'].get('tool')=='test':
            obs = event['observation']
            path = session/('public-%02d'%event['action_index'])
            item = engine.replay(grader,path,'public',obs['source_sha256'])
            require(item['category']==obs['category'],'Feedback mismatch')
            jobs.append(item)
    require(len(jobs)==result['public_test_calls'],'Incomplete public replay')
    independent = None
    if result['submitted']:
        h = sha(session/'submission'/read(session/'session.json')['deliverable'])
        terminal = engine.replay(grader,session/'terminal','terminal',h)
        independent = engine.replay(grader,root/'reserved-evaluation','heldout',h)
        require(terminal==read(root/'terminal.json')==result['terminal'] and
                independent==read(root/'reserved-evaluation.json')==result['reserved_evaluation'],
                'Changed evaluation')
        jobs.append(terminal)
    return jobs,independent

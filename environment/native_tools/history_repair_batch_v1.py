"""Bounded historical-repair sampling of frozen, qualified material episodes.

Plans come from history_repair_consumer_v1. The base task retains its runtime and
independent grading; this controller only sequences episodes and seals records.
No retry of a started episode, no replacement sampling, no heldout selection.
"""
import argparse,getpass,json,time
from pathlib import Path
from environment.task_consumer_v5 import PRODUCER_FILES,ROOT
from environment.native_tools.run_history_repair_v1 import execute as run_episode
from environment.frozen_eda_job_v1 import save,sha
from environment.native_tools.package_batch import evidence_files,infrastructure_stop
from task_families.production_lock import exclusive
from scripts.check_history_repair_replay_v1 import check as replay
from environment.native_tools.completed_builds_v1 import prune

SOURCES=sorted(set(PRODUCER_FILES+['environment/native_tools/history_repair_batch_v1.py',
    'environment/native_tools/package_batch.py','environment/native_tools/completed_builds_v1.py',
    'environment/frozen_eda_job_v1.py','task_families/production_lock.py',
    'scripts/check_history_repair_replay_v1.py','scripts/history_repair_exchange_v1.py','scripts/generated_exchange_v6.py','scripts/history_repair_behavior_v1.py']))


def read(p):return json.loads(Path(p).read_text())


def validate(design):
    if set(design)!={'schema','sources','episodes','limits','research_question','stop_rule'} or design['schema']!='history-repair-model-batch-v1':
        raise ValueError('Exact frozen model batch required')
    if design['sources']!={n:sha(ROOT/n) for n in SOURCES}:raise ValueError('Batch source changed or missing')
    limits=design['limits']
    if (set(limits)!={'max_episode_starts','reported_tokens_stop_after_episode','wall_seconds_stop_after_episode','prune_completed_builds'}
            or type(limits['prune_completed_builds'])!=bool
            or type(limits['max_episode_starts'])!=int or not 1<=len(design['episodes'])<=limits['max_episode_starts']<=6
            or type(limits['reported_tokens_stop_after_episode'])!=int or not 1<=limits['reported_tokens_stop_after_episode']<=1000000
            or type(limits['wall_seconds_stop_after_episode'])!=int or not 1<=limits['wall_seconds_stop_after_episode']<=28800):
        raise ValueError('Explicit bounded starts, token and wall stops required')
    ids=set();identities=set()
    for row in design['episodes']:
        if set(row)!={'episode_id','plan','plan_sha256'}:raise ValueError('Exact episode identity required')
        name=row['episode_id']
        if not isinstance(name,str) or not name or not name.replace('-','').replace('_','').isalnum() or name in ids:raise ValueError('Unique safe episode ID required')
        ids.add(name)
        if sha(row['plan'])!=row['plan_sha256']:raise ValueError('Changed frozen episode plan')
        p=read(row['plan'])
        if row['plan_sha256'] in identities:raise ValueError('Repeated episode plan would duplicate exchange identity')
        identities.add(row['plan_sha256'])
        if p.get('mode')!='model' or len(p.get('trials',[]))!=1 or p.get('schema')!='native-history-repair-study-v1':
            raise ValueError('One real-model material episode per plan required')
        if p.get('producer_sources')!={n:sha(ROOT/n) for n in PRODUCER_FILES}:raise ValueError('Episode consumer changed')
    return design


def execute(planfile,out,password=None):
    p=read(planfile)
    return run_episode(planfile,p['trials'][0]['trial_id'],out,password)


def batch(designfile,out,password=None):
    designfile,out=Path(designfile).resolve(),Path(out).resolve();design=validate(read(designfile));frozen_hash=sha(designfile)
    with exclusive(out):
        frozen=out/'design.json'
        if frozen.exists():
            if frozen.read_bytes()!=designfile.read_bytes():raise ValueError('Changed resume design')
        else:frozen.write_bytes(designfile.read_bytes())
        records=[];tokens=0;seconds=0;reason=None
        def persist():
            result=dict(schema='history-repair-model-batch-results-v1',planned=len(design['episodes']),completed_records=len(records),
                launched=sum((out/(row['episode_id']+'-launch.json')).exists() for row in design['episodes']),
                model_bootstrap_started=sum((out/row['episode_id']/'started.json').exists() for row in design['episodes']),
                records=records,reported_tokens=tokens,observed_execution_seconds=seconds,stopped_reason=reason)
            save(out/'results.json',result);return result
        if not (out/'results.json').exists():persist()
        for row in design['episodes']:
            if sha(designfile)!=frozen_hash or sha(row['plan'])!=row['plan_sha256']:raise ValueError('Frozen design changed')
            dest=out/row['episode_id'];seal=dest/'completion.json';launch=out/(row['episode_id']+'-launch.json');observation=out/(row['episode_id']+'-observation.json')
            if dest.exists() or launch.exists():
                if not seal.exists() or not launch.exists() or not observation.exists():
                    raise RuntimeError('Started or incomplete episode preserved; inspect exact runtime, no automatic retry')
                c=read(seal);r=read(dest/'result.json');started=read(launch)
                if (started['design_sha256']!=frozen_hash or started['plan_sha256']!=row['plan_sha256']
                        or c!={'result_sha256':sha(dest/'result.json'),'plan_sha256':row['plan_sha256'],'evidence_files':evidence_files(dest)}):
                    raise ValueError('Completed episode evidence changed')
                elapsed=read(observation)['execution_seconds']
            else:
                if tokens>=design['limits']['reported_tokens_stop_after_episode']:reason='reported_token_stop';break
                if seconds>=design['limits']['wall_seconds_stop_after_episode']:reason='elapsed_stop';break
                # Exclusive durable launch intent precedes every invocation,
                # including preflight. A crash cannot silently start it twice.
                with launch.open('x') as f:json.dump(dict(design_sha256=frozen_hash,plan_sha256=row['plan_sha256'],at_unix=time.time()),f)
                t=time.monotonic()
                try:r=execute(row['plan'],dest,password)
                except Exception as e:
                    reason='controller_exception';save(observation,dict(exception_type=type(e).__name__,execution_seconds=time.monotonic()-t));persist();raise
                elapsed=time.monotonic()-t
                save(seal,dict(result_sha256=sha(dest/'result.json'),plan_sha256=row['plan_sha256'],evidence_files=evidence_files(dest)))
                save(observation,dict(execution_seconds=elapsed))
            records.append(dict(episode_id=row['episode_id'],plan_sha256=row['plan_sha256'],result_sha256=sha(dest/'result.json'),
                submitted=r.get('submitted',False),reward=(r.get('terminal') or {}).get('reward'),category=(r.get('terminal') or {}).get('category'),
                model_bootstrap_started=(dest/'started.json').exists(),reported_tokens=r.get('reported_tokens',0),execution_seconds=elapsed))
            tokens+=r.get('reported_tokens',0);seconds+=elapsed
            print(json.dumps(records[-1]),flush=True)
            if infrastructure_stop(r):reason='infrastructure_stop';persist();break
            persist()
            auditfile=out/(row['episode_id']+'-replay.json')
            try:
                checked=replay(dest)
                if auditfile.exists() and read(auditfile)!=checked:
                    raise ValueError('Saved replay differs')
                if not auditfile.exists():save(auditfile,checked)
            except Exception as e:
                reason='audit_stop';persist()
                save(out/(row['episode_id']+'-audit-stop.json'),dict(exception_type=type(e).__name__))
                break
            cleanup=out/(row['episode_id']+'-cleanup.json')
            if design['limits']['prune_completed_builds'] and not cleanup.exists():
                # Seal and persist the trial before optional storage maintenance.
                # A maintenance error cannot erase its model result or trigger retry.
                save(cleanup,prune(dest,read(row['plan'])['config']))
        if reason is None and len(records)==len(design['episodes']):reason='complete'
        return persist()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('design');p.add_argument('out');p.add_argument('--ask-sudo-password',action='store_true');a=p.parse_args()
    password=getpass.getpass('Authorized isolated runtime credential: ') if a.ask_sudo_password else None
    print(json.dumps(batch(a.design,a.out,password),indent=2))

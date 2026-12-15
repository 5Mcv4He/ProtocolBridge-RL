"""Rebuild the public inventory without using evaluation outcomes for selection."""
from collections import Counter
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.trajectory_uses import load_training, checked, sha
from research.evaluation_inventory import read
from task_families.repair_conditions_v2 import require
from scripts.diagnostic_candidates_v1 import produce
from task_families.diagnostics_v1.generate import material
from task_families.diagnostics_v1.selection import baskets

BASE = Path('experiments/semantic-calibration-v1')
STUDY = Path('experiments/activity-v1')


def reproduce():
    with TemporaryDirectory() as tmp:
        work=Path(tmp)/'trial'
        produce(read(STUDY/'objects.json'),work)
        require(sha(work/'index.json')==sha(STUDY/'candidates.json'),'Candidate matrix changed')
        decision=read(STUDY/'selection.json')
        mapping=read(STUDY/'H-review.json')['rows'][0]['public'][0]
        collision=read(STUDY/'P/results.json')['rows'][0]['grade_audit'][-1]
        chosen=baskets(decision['objects'],mapping['expected_local']!=mapping['public_actual_local'],
                       collision['detected']==4 and collision['distinct_signatures']<5)
        for key,value in chosen.items():
            require(json.loads(json.dumps(value))==decision[key],'Selection differs')
        for base,goal in chosen['failure_guided']:
            meta,files,_,_=material(base,goal)
            for name,text in files.items():
                require((Path('tasks')/meta['task_id']/name).read_bytes()==text.encode(),'Changed material')
            require((work/base/goal/'spec.md').read_bytes()==files['spec.md'].encode(),'Wrong contract')


def costs(rows):
    jobs=[j for j in rows if 'compile_seconds' in j]
    return dict(compiles=len(jobs),compile_seconds=sum(j['compile_seconds'] for j in jobs),
                simulations=sum(j.get('simulations',1) for j in jobs),
                simulation_seconds=sum(j['simulation_seconds'] for j in jobs))


def collect():
    previous=BASE/'delivery/inventory.json'
    old=read(previous)
    records=[]
    exports=[]
    interrupted=STUDY/'P-interruption.json'
    for group in ('H','P','Q','D'):
        block=STUDY/group
        design=read(STUDY/(group+'-plan.json'))
        batch=read(block/'results.json')
        for t in batch['started']:
            eid=t['episode_id']
            trial,=[x for x in design['episodes'] if x['trial_id']==eid]
            base=trial.get('base_task_id',trial['task_id'])
            pair=dict(trial=eid,group=group,base=base,task=trial['task_id'],
                      condition=trial.get('arm',trial.get('goal','implementation')),
                      tokens=t['reported_tokens'],seconds=t['execution_seconds'],
                      reward=t['reward'],category=t['category'],submitted=t['submitted'])
            if eid==read(interrupted)['episode']:
                item=read(interrupted)
                require(item['plan_sha256']==trial['frozen_plan_sha256'] and item['reward'] is None
                        and item['reported_tokens']==pair['tokens'] and not t['submitted'],'Lost interruption')
                records.append(dict(pair,audited=False,trusted=False,valid=False,uses=['exclude_from_reward_selection']))
                continue
            r,=[x for x in batch['rows'] if x['trial_id']==eid]
            manifest=block/'exchange'/eid/'manifest.json'
            h=r['manifest_sha256']
            exported,=load_training(manifest,h)
            for name,digest in checked(manifest,h)['files'].items():
                require(sha(manifest.parent/name)==digest,'Changed export file')
            require(exported['episode_id']==trial['frozen_plan_sha256']+':'+eid==r['episode_id']
                    and r['base_task_id']==base and r['task_id']==trial['task_id']==exported['task_id']
                    and r['outcome']==exported['outcome'] and t['reward']==r['outcome']['reward']
                    and t['submitted']==r['outcome']['submitted']
                    and r['resources']==exported['resources'] and pair['tokens']==r['resources']['tokens'],
                    'Exchange totals mismatch')
            if group!='H':
                jobs=r['grade_audit']
                require(len(jobs)==len(r['tests'])+int(pair['submitted']),'Grade count differs')
                for test,j in zip(r['tests'],jobs):
                    require(j['evaluation_role']=='public' and j['category']==test['category']
                            and j['source_sha256']==test['sha256'],'Public mismatch')
                if pair['submitted']:
                    j=jobs[-1]
                    require(j['evaluation_role']=='terminal' and j['source_sha256']==r['final_sha256']
                            and j['reward']==pair['reward'] and j['category']==pair['category']
                            and j['verification_complete']==r['grade_bound'],'Unbound terminal')
            else:
                jobs=r['resources']['grade_costs_training']
            exports.append(dict(manifest=str(manifest),sha256=h,records=1))
            records.append(dict(pair,audited=True,valid=r['outcome']['valid_submission'],
                trusted=r['grade_bound'],public=[t['status'] for t in r['tests']],
                public_final=r['final_public'],final=r['final_sha256'],uses=r['uses'],
                model_seconds=r['resources']['model_step_wall_seconds'],calls=r['calls'],**costs(jobs)))
    require(len({r['trial'] for r in records})==len(records)==len(exports)+1,'Dropped or duplicated trial')
    inventory=dict(schema='reviewed-exchange-inventory-v20',base_inventory=str(previous),base_sha256=sha(previous),
        records=old['records']+len(records),available_tool_trajectories=old['available_tool_trajectories']+len(exports),
        new_model_trials=len(records),new_complete_exchange_records=len(exports),exports=exports,
        research_only=[dict(file=str(interrupted),sha256=sha(interrupted))])
    return inventory,records


def report(out):
    reproduce()
    inv,records=collect()
    with (BASE/'results/tasks.csv').open() as f:
        tasks=list(csv.DictReader(f))
    table=[]
    for task in tasks:
        k=task['task']
        batch=[r for r in records if r['base']==k]
        outcomes=Counter(r['reward'] for r in batch)
        table.append(dict(task=k,family=task['family'],base_form=task['form'],pool_open=task['generated_open'],
            prior_records=int(task['records']),records=int(task['records'])+len(batch),new=len(batch),
            one=outcomes[1],zero=outcomes[0],null=outcomes[None],
            **{key:sum(r[key] for r in batch) for key in ('submitted','valid','audited','trusted','tokens','seconds')},
            trials=' '.join(r['trial'] for r in batch)))
    require(sum(t['records'] for t in table)==inv['records'],'Unexpected base identity')
    groups={}
    for key in ('H','P','Q','D','all'):
        rows=[r for r in records if r['group']==key or key=='all']
        groups[key]=dict(starts=len(rows),**{k:sum(r.get(k,0) for r in rows) for k in
            ('audited','trusted','submitted','valid','tokens','seconds','compiles','compile_seconds',
             'simulations','simulation_seconds')},one=sum(r['reward']==1 for r in rows),
             zero=sum(r['reward']==0 for r in rows),null=sum(r['reward'] is None for r in rows))
    gate=[r for path in sorted((STUDY/'gates').glob('*.json')) for r in read(path).get('jobs',[])]
    info=dict(scope='New trials. Execution seconds include solver and separate evaluation. EDA columns cover public and terminal only.',
              covered=sum(t['records']>0 for t in table),groups=groups,gate=costs(gate),
              challenges=costs(read(STUDY/'collision.json')['jobs']),rows=records)
    out.mkdir(parents=True)
    for name,item in [('inventory',inv),('trials',info)]:
        (out/(name+'.json')).write_text(json.dumps(item,indent=2)+'\n')
    with (out/'tasks.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(table[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(table)


if __name__=='__main__':
    import sys
    report(Path(sys.argv[1]))

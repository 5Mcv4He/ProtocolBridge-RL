"""Offline reconstruction of the active UART and batch diagnostic study."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from environment.activity_feedback_v1 import diagnostic
from research.activity_v1 import costs, checked, load_training
from research.diagnostic_selection_v2 import choose
from scripts.activity_pool_v2 import catalog
from scripts.exchange_reduction_v1 import derive, deletion_only
from task_families.diagnostics_v2.pool import query, read, sha, require, resolve, HOME, OLD, ROOT
from verification_resources.uart_active_v1 import task
from verification_resources.uart_active_v1.bank import audit, parse, GAPS


def relative(path):
    return str(path.relative_to(ROOT))


def collect():
    previous=OLD/'results/inventory.json'
    base=read(previous)
    records=[]
    exports=[]
    meter=read(HOME/'meter.json')
    receipts={r['evidence'] for r in meter['jobs']}
    require(len(receipts)==len(meter['jobs']) and all(sum(x[k] for x in meter['jobs'])==v
            for k,v in meter['total'].items()),'Missing or duplicated industrial work')
    require(choose()==read(HOME/'selection.json'),'Decision has drifted')
    for group in ('F','U','N'):
        block=HOME/group
        design=read(HOME/(group+'-plan.json'))
        batch=read(block/'results.json')
        require(design['window_sha256']==sha(HOME/'window.json'),'Window mismatch')
        if group=='N':
            require([[x['base_task_id'],x['goal']] for x in design['episodes']]==choose()['choices']['combined'],
                    'Wrong adaptive sample')
        for plan,start,r in zip(design['episodes'],batch['started'],batch['rows'],strict=True):
            eid=r['trial_id']
            manifest=block/'exchange'/eid/'manifest.json'
            h=r['manifest_sha256']
            row,=load_training(manifest,h)
            for name,digest in checked(manifest,h)['files'].items():
                require(sha(manifest.parent/name)==digest,'Artifact hash mismatch')
            require(eid==start['episode_id']==plan['trial_id'] and row['episode_id']==r['episode_id']
                    ==plan['frozen_plan_sha256']+':'+eid and r['task_id']==row['task_id']==plan['task_id']
                    and start['reward']==row['outcome']['reward'] and start['submitted']==row['outcome']['submitted']
                    and r['arm']==plan['feedback'] and r['goal']==plan['goal']
                    and r['base_task_id']==plan['base_task_id'] and r['resources']==row['resources']
                    and r['outcome']==row['outcome'] and start['reported_tokens']==r['resources']['tokens']
                    and r['execution_seconds']==start['execution_seconds'],'Unmatched experiment')
            if group=='U':
                meta,files,_,_=task.material()
                for n,v in files.items():
                    require((ROOT/'tasks'/task.TASK/n).read_bytes()==v.encode(),'Wrong UART material')
                family='uart_rx'
            else:
                meta,_,z,_=resolve(plan['base_task_id'],plan['goal'])
                c=z['contract']
                family='fifo' if 'depth' in c else 'ahb' if 'base' in c else 'apb'
            folder=ROOT/'tasks'/meta['task_id']
            require(plan['task_id']==meta['task_id'] and sha(folder/'spec.md')==plan['spec_sha256']
                    and sha(folder/'task.json')==plan['metadata_sha256']
                    and sha(folder/'workspace'/meta['deliverable'])==plan['initial_sha256'],'Changed input')
            jobs=r['grade_audit']
            events=[e for e in row['tool_events'] if e['executed'] and e['action']['tool']=='test']
            require(len(events)==len(r['tests'])==len(jobs)-int(start['submitted']),'Dropped grade')
            hints=[]
            for test,event,j in zip(r['tests'],events,jobs):
                obs=event['observation']
                digest=obs['source_sha256']
                require(j['source_sha256']==digest==test['sha256'] and j['evaluation_role']=='public'
                        and j['category']==test['category']==obs['category'] and test['status']==obs['status']
                        and test['received']==event['observation_delivered'],'Wrong public evidence')
                if plan['feedback']=='constraints':
                    raw=folder/'workspace'/meta['deliverable'] if digest==plan['initial_sha256'] else (
                        manifest.parent/'artifacts'/(digest+'.txt'))
                    require(sha(raw)==digest and diagnostic(c,plan['goal'],raw.read_bytes(),j)==obs.get('input_check'),
                            'Bad public feedback')
                if 'input_check' in obs:
                    require(plan['feedback']=='constraints','Unexpected diagnosis')
                    hints.append(dict(action=test['action'],received=test['received'],detail=obs['input_check']))
                if group=='U':
                    evidence=read(HOME/'uart-public.json')
                    data=(manifest.parent/'artifacts'/(digest+'.txt')).read_bytes()
                    actual=audit(parse(data),GAPS['public'],'\n'.join(evidence['markers']))
                    require(evidence['public_sha256']==digest and evidence['evidence']==j['evidence_sha256']
                            and all(j[k]==v for k,v in actual.items()),'Serial public trace changed')
            if start['submitted']:
                last=jobs[-1]
                require(last['evaluation_role']=='terminal' and last['reward']==start['reward']
                        and last['source_sha256']==r['final_sha256']==row['final_submission']['sha256']
                        and last['verification_complete']==r['grade_bound'],'Wrong final delivery')
            for j in jobs:
                if j['verification_complete']:
                    require(j['evidence_sha256'] in receipts and j['simulation_exit']==j['compile_exit']==0,
                            'Missing job')
                else:
                    require(j['category']=='invalid_submission' and j['reward'] is None,'Invalid grade')
            exports.append(dict(manifest=relative(manifest),sha256=h,records=1))
            records.append(dict(trial=eid,group=group,base=r['base_task_id'],task=r['task_id'],
                lineage=family,goal=r['goal'],feedback=r['arm'],public=[t['status'] for t in r['tests']],
                hints=hints,submitted=start['submitted'],valid=r['outcome']['valid_submission'],audited=True,
                trusted=r['grade_bound'],reward=start['reward'],final=r['final_sha256'],uses=r['uses'],
                final_tests=r['final_public'],tokens=start['reported_tokens'],seconds=start['execution_seconds'],
                model_seconds=r['resources']['model_step_wall_seconds'],**costs(jobs)))
    require(len(records)==len(set(x['trial'] for x in records)),'Duplicate episode')
    replay=read(HOME/'replay.json')
    require(all(sha(ROOT/f)==h for f,h in replay['source_sha256'].items())
            and sorted((x['trial'],x['manifest_sha256']) for x in replay['verified'])==
            sorted((r['trial'],e['sha256']) for r,e in zip(records,exports,strict=True)),
            'Export replay mismatch')
    limits=read(HOME/'window.json')
    require(len(records)<=limits['max_starts'] and len(receipts)<=limits['max_new_grade_jobs']
            and meter['total']['simulations']<=limits['max_simulations'],'Window exceeded')
    reduction=read(HOME/'reduction.json')
    info=reduction['source']
    src,meta,original,minimum=derive('N',info['trial'],info['public_action'])
    require(info['initial']==sha(src) and deletion_only(original,minimum)
            and len(minimum)==info['minimum'] and meta['task_id']==info['parent']
            and [j['reward'] for j in reduction['jobs']]==[0,1,0]
            and all(j['verification_complete'] and j['evidence_sha256'] in receipts
                    for j in reduction['jobs']),'Invalid reduction')
    legacy=read(HOME/'legacy.json')
    require(legacy['material_sha256']==sha(OLD/'legacy.json') and
            legacy['script_sha256']==sha(ROOT/'scripts/legacy_native_v1.py')
            and all(j['task_id']==k['task_id'] and j['workspace']==k['workspace']
                    and not j['native_rollout_admitted'] and j['model_requests']==0
                    for j,k in zip(legacy['jobs'],read(OLD/'legacy.json')['jobs'],strict=True)),
            'Unexpected legacy credit')
    inventory=dict(schema='reviewed-exchange-inventory-v21',base_inventory=relative(previous),
        base_sha256=sha(previous),records=base['records']+len(records),
        available_tool_trajectories=base['available_tool_trajectories']+len(exports),
        new_model_trials=len(records),new_complete_exchange_records=len(exports),exports=exports)
    return inventory,records


def throughput():
    total=[]
    matched=[]
    for f in sorted((HOME/'gates').glob('*-plan.json')):
        k=read(f)['contract']['task_id']
        proof=read(f.with_name(k+'.json'))
        total.extend([proof['fixed'],proof['reserved']])
        compare=HOME/'compare'/(k+'.json')
        if compare.exists():
            single=read(compare)
            require(single['plan_sha256']==sha(f) and single['batch_sha256']==proof['fixed']['evidence_sha256'],
                    'Wrong comparison')
            for a,b in zip(single['jobs'],proof['fixed']['jobs'],strict=True):
                require(a['trace_match'] and all(a[j]==b[j] for j in
                        ('step','reward','category','checked','detected','distinct_signatures','goal')),
                        'Divergent comparison')
            matched.append((single['jobs'],proof['fixed']))

    def sums(banks):
        return dict(compiles=len(banks),simulations=sum(len(b['jobs']) for b in banks),
                    compile_seconds=sum(b['compile_seconds'] for b in banks),
                    simulation_seconds=sum(j['simulation_seconds'] for b in banks for j in b['jobs']),
                    wall_seconds=sum(b['wall_seconds'] for b in banks))
    return dict(all_banks=sums(total),matched_banks=sums([b for _,b in matched]),
                separate=sums([dict(j,jobs=[j]) for jobs,_ in matched for j in jobs]))


def report(out):
    inv,rows=collect()
    with (OLD/'results/tasks.csv').open() as f:
        table=list(csv.DictReader(f))
    table.append(dict(task=task.TASK,family='uart-active-v1',base_form='coverage_completion',
                      pool_open='False',records='0'))
    for t in table:
        items=[r for r in rows if r['base']==t['task']]
        t.update(prior_records=int(t['records']),records=int(t['records'])+len(items),new=len(items),
                 one=sum(x['reward']==1 for x in items),zero=sum(x['reward']==0 for x in items),
                 null=sum(x['reward'] is None for x in items),trials=' '.join(r['trial'] for r in items),
                 **{k:sum(x[k] for x in items) for k in ('submitted','valid','trusted','audited','tokens','seconds')})
    require(sum(t['records'] for t in table)==inv['records'],'Unassigned trial')
    groups={}
    for key in ['category','constraints','U','N','all']:
        subset=[r for r in rows if key=='all' or r['group']==key or (r['group']=='F' and r['feedback']==key)]
        groups[key]=dict(starts=len(subset),passed=sum(r['reward']==1 for r in subset),
            public=Counter(s for r in subset for s in r['public']),uses=Counter(u for r in subset for u in r['uses']),
            **{k:sum(r[k] for r in subset) for k in ['trusted','tokens','seconds','compiles','simulations',
                                                     'compile_seconds','simulation_seconds','model_seconds']})
    candidates=list(query())
    stats=dict(groups=groups,rows=rows,gate=throughput(),diagnostics=Counter(x['status'] for x in candidates),
               measured=sum(t['records']>0 for t in table),distinct_finals=len(set(r['final'] for r in rows)),
               scope='Execution includes independent evaluation. Per-trial EDA covers public + terminal. Keep each lineage together, including related parent tasks and mutants. No random per-trial holdout.')
    out.mkdir(parents=True)
    for name,item in [('inventory',inv),('trials',stats)]:
        (out/(name+'.json')).write_text(json.dumps(item,indent=2)+'\n')
    # Prevent per-episode random splits across related objects, objectives or feedback arms.
    with (out/'activities.csv').open('w') as f:
        fields=['base','domain','goal','file','objective_group','verification','runtime','gate','current_trials']
        writer=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
        writer.writeheader()
        for entry in catalog():
            entry['current_trials']=' '.join(r['trial'] for r in rows if r['task']==entry['task_id'])
            writer.writerow({key:entry[key] for key in fields})
    with (out/'tasks.csv').open('w') as file:
        writer=csv.DictWriter(file,fieldnames=list(table[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(table)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    report(p.parse_args().out)

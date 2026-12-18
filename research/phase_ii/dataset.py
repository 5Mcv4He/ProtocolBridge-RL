"""Build standalone public evaluation views. Never consult reserved results or private storage."""
import argparse
import json
from pathlib import Path
from shutil import copyfile

from . import capabilities, consumer, repairs, study, screen
from .report import ck, load, STUDY, require


def records(rows, include):
    for r in rows:
        branch='training' if r['reviewed'] else 'interruptions'
        path=STUDY/branch/(r['trial']+'.json')
        yield 'primary', r, path
    for cohort in include:
        root=study.ROOT/cohort
        for z in study.review(root):
            key=z['trial']
            yield cohort,dict(z,model='deepseek-flash',provider='deepseek',
                              reviewed=z['stop']!='public_infrastructure',
                              feedback=('category+first_difference' if z.get('signal') else
                                        'category+state' if z['limits']['status'] else 'category')),root/(key+'.json')


def usage(task,r):
    reasons=[]
    if not r['reviewed']:
        reasons.append('public_interruption' if r.get('stop')=='public_infrastructure'
                       else 'incomplete_audit')
    if task['review_condition']:
        reasons.append('launch_accounting')
    if task.get('quality_pause'):
        reasons.append(task['quality_pause'])
    if not r['submitted']:
        reasons.append('not_submitted')
    if r['reward'] is None:
        reasons.append(r['category'])
    tags=['process_review' if r['reviewed'] else 'interruption_review']
    if not reasons:
        tags.append('confirmed_failure' if r['reward']==0 else 'delivery_candidate')
        if r['repair_opportunity_chain']:
            tags.append('repair_candidate')
    if r['regression_observed']:
        tags.append('regression_review')
    if r['submitted_untested']:
        tags.append('untested_review')
    return reasons,tags


def catalogue(rows):
    items={t['condition']:t for t in capabilities.catalogue(rows)}
    for t in items.values():
        for k in ('models','limits','observed_feedback','research_uses'):
            del t[k]
        t['parent']=None
    for row,item in repairs.inventory():
        base=items[item['parent']]
        fields={k:item[k] for k in ('spec','initial','condition','parent')}
        items[item['condition']]=dict(base,**fields,activity='debug',primary='debug',
                                      requirements=sorted(set(base['requirements'])|{'debug'}),
                                      goal='repair_full_contract',start='failed_submission',
                                      parent_trial=row['trial'])
    return items


def export(root, include, *, archived=False):
    rows,_=load()
    tasks=catalogue(rows)
    if 'pin' in include:
        require('spool' in include,'Include the published UART parents first')
    if 'spool' in include:
        from .extension import composition
        # Join the historical TX family rather than splitting by frame format.
        sender_groups={r['keep_together'] for r in rows if r['family']=='finite-uart-task-v1'}
        require(len(sender_groups)==1,'Review UART provenance before export')
        for item in composition():
            tasks[item['condition']]=dict(item,base=item['task'],domain='serial',family='uart_spool',
                activity='completion',primary='capacity',goal='queue_completion',start='module_header',
                interface='UART TX',requirements=['capacity','order','reset','flow_control','state'],
                complexity='inflight_and_waiting',faults=[],gate='uart-spool-v1',
                verifier='queue-pin-plus-wire-v1',runtime='revision-study-v1',public_protocol='category',
                parent=None,review_condition=False,keep_together=next(iter(sender_groups)))
    if 'pin' in include:
        from . import pinpoint
        base,repair=pinpoint.specs(pinpoint.derive())
        parent=tasks[base['condition']]
        tasks[repair['condition']]=dict(parent,**repair,activity='debug',primary='debug',
            requirements=sorted(set(parent['requirements'])|{'debug'}),
            goal='repair_full_contract',start='failed_public_candidate')
    for cohort in ('hold','focus','trim'):
        if cohort not in include:
            continue
        if cohort=='hold':
            from . import hold
        elif cohort=='focus':
            from . import focus as hold
        else:
            from . import trim as hold
        for item,_ in hold.inventory():
            parent=tasks[item['parent']]
            tasks[item['condition']]=dict(parent,**item,activity='debug',
                primary='debug' if cohort=='trim' else 'timing',
                requirements=sorted(set(parent['requirements'])|{'debug'}),
                goal='repair_full_contract',start='failed_submission')
    if not archived:
        for t in tasks.values():
            if screen.paused(t):
                t['quality_pause']=screen.REASON
    root.mkdir(parents=True,exist_ok=False)
    seen=set()
    n=0
    with (root/'records.jsonl').open('x') as records_file, (root/'tasks.jsonl').open('x') as task_file:
        for cohort,r,path in records(rows,include):
            t=tasks[r['condition']]
            rec=ck.read(path)
            if t['condition'] not in seen:
                seen.add(t['condition'])
                t['visible']=rec['initial']
                print(json.dumps(t,ensure_ascii=False,sort_keys=True),file=task_file)
            require(rec['initial']==t['visible'],'Mixed treatment starts')
            reasons,tags=usage(t,r)
            data={k:r[k] for k in ('trial','condition','provider','model','limits','feedback','reward',
                                    'tokens','category','reviewed','submitted','submitted_untested','source')}
            data.update(cohort=cohort,arm=r.get('arm'),submission=rec.get('submission'),
                        trace=rec['trace'],requests=rec['requests'],repair=r['repair_opportunity_chain'],
                        candidate='delivery_candidate' in tags,exclude=reasons,usage=tags,
                        receipt=ck.sha(path),terminal=rec.get('terminal'),public=rec['public'],
                        exact_weights=None,token_ids=None,behavior_probabilities=None)
            consumer.check(t,data)
            print(json.dumps(data,sort_keys=True,ensure_ascii=False),file=records_file)
            n+=1
    copyfile(consumer.__file__,root/'consumer.py')
    index=dict(schema='bridge-evaluation-1',files={p.name:ck.sha(p) for p in sorted(root.iterdir())},
               records=n,tasks=len(seen))
    manifest=root/'manifest.json'
    manifest.write_text(json.dumps(index,indent=2,sort_keys=True)+'\n')
    pin=ck.sha(manifest)
    require(sum(1 for _ in consumer.load(root,pin))==n,'Incomplete product')
    return pin


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--include',action='append',default=[],choices=['pilot','block1','block2','spool','pin','repeat','hold','focus','trim'])
    p.add_argument('--archived',action='store_true',
                   help='Rebuild pre-router-review selections for historical analysis only')
    args=p.parse_args()
    require(not args.archived or set(args.include)<={'pilot','block1','spool'},
            'Archived selections cannot be used for new studies')
    require(len(set(args.include))==len(args.include),'Repeated cohort')
    print(export(args.output,args.include,archived=args.archived))


if __name__=='__main__':
    main()

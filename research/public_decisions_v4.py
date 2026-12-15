"""Audit feedback exposure and final-file selection without using any held-out outcomes."""
from collections import Counter
import json
from pathlib import Path

from task_families.diagnostics_v3.pool import HOME as PREV, ROOT, read, require, sha

HOME = PREV.parent/'activity-v4'


def decision(plan,row):
    require(plan['task_id']==row['task_id'] and plan['trial_id']==row['trial_id']
            and [row['condition'][k] for k in ('max_actions','max_requests','max_tests')]==[20,20,4],
            'Different experimental condition')
    current = plan['initial_sha256']
    tests = iter(row['tests'])
    grades = iter(g for g in row['grade_audit'] if g['evaluation_role']=='public')
    changes,seen,repeated = [],{},[]
    counts = Counter()
    final = None
    first_pass = None
    exposures = []
    for event in row['actions']:
        if not event['executed']:
            continue
        idx = event['index']
        kind = event['tool']
        require(not final,'Action after submit')
        if kind=='edit':
            raw = event['sha256']
            if raw!=current:
                changes.append((idx,raw))
            current = raw
        elif kind=='test':
            test,grade = next(tests),next(grades)
            status = test['status']
            require(current==event['sha256']==test['sha256']==grade['source_sha256']
                    and idx==test['action'] and status==event['status']
                    and test['delivered'] and test['received']==event['received'] and test['category']==grade['category']
                    and grade['reward']=={'PASS':1,'FAIL':0,'INVALID':None}[status]
                    and grade['verification_complete']==(status!='INVALID'),'Unbound public test')
            counts[status]+=1
            if current in seen:
                prior = seen[current]
                require(prior['status']==status and prior['category']==test['category'],
                        'Public verdict changed for the same file')
                repeated.append(dict(action=idx,prior=prior['action'],status=status,
                                     after_other_bytes=bool(changes and changes[-1][0]>prior['action']),
                                     earlier_received=prior['received']))
            seen[current]=test
            if test['received']:
                exposures.append((idx,current,status))
                if status=='PASS' and first_pass is None:
                    first_pass = idx
        elif kind=='submit':
            require(event['status']=='SUBMITTED' and current==event['sha256']==row['final_sha256'],
                    'Unexpected submission')
            final = idx
    require(final and next(tests,None) is None and next(grades,None) is None,'Incomplete episode')
    terminal, = [g for g in row['grade_audit'] if g['evaluation_role']=='terminal']
    reward = terminal['reward']
    require(terminal['source_sha256']==current and row['outcome']['reward']==reward
            and terminal['verification_complete']==row['grade_bound']==(reward is not None),'Wrong terminal record')
    remaining = row['condition']['max_tests']-sum(counts.values())
    require(remaining==row['remaining_tests']>=0,'Unexplained budget')
    last = changes[-1][0] if changes else 0
    exposed = [s for i,h,s in exposures if h==current]
    state = seen[current]['status'] if current in seen else 'UNTESTED'
    require(reward is None or (type(reward) in (int,float) and reward in (0,1)),'Nonbinary score')
    require(final<=20 and row['model_responses']<=20,'Over budget')
    require(all(t['received'] for t in row['tests']),'Unreceived feedback needs separate analysis')
    return dict(trial=row['trial_id'], task=row['task_id'], group=row['trial_id'].split('-')[1],
                tests=counts,received=len(exposures),repeat_tests=repeated,remaining=remaining,
                first_received_pass=first_pass,changed_after_pass=bool(first_pass and last>first_pass),
                final_public=state,final_received=exposed[-1] if exposed else None,
                checked_after_last_change=current in seen and seen[current]['action']>last,
                measured_after_last_change=any(i>last and s!='INVALID' for i,h,s in exposures),
                spare_actions=row['condition']['max_actions']-final,
                spare_requests=row['condition']['max_requests']-row['model_responses'],
                terminal=None if reward is None else int(reward),summary_only=bool(row.get('visibility') and row['trial_id']=='av3-e-00'))


def counts(rows):
    return dict(trials=len(rows),tests=sum((Counter(r['tests']) for r in rows),Counter()),
                received=sum(r['received'] for r in rows),
                repeated=Counter(t['status'] for r in rows for t in r['repeat_tests']),
                repeated_after_change=sum(t['after_other_bytes'] for r in rows for t in r['repeat_tests']),
                repeated_after_receipt=sum(t['earlier_received'] for r in rows for t in r['repeat_tests']),
                pass_received=sum(bool(r['first_received_pass']) for r in rows),
                changed_after_pass=sum(r['changed_after_pass'] for r in rows),
                delivered_failure=sum(r['final_received']=='FAIL' for r in rows),
                measured_after_last_change=sum(r['measured_after_last_change'] for r in rows),
                final=Counter(r['final_public'] for r in rows),
                untested_with_credit=sum(r['final_public']=='UNTESTED' and r['remaining']>0 for r in rows),
                exhausted=sum(r['remaining']==0 for r in rows),
                exhausted_with_repeat=sum(not r['remaining'] and bool(r['repeat_tests']) for r in rows),
                exhausted_with_invalid=sum(not r['remaining'] and bool(r['tests']['INVALID']) for r in rows),
                exhausted_with_either=sum(not r['remaining'] and bool(r['tests']['INVALID'] or r['repeat_tests'])
                                          for r in rows),
                sessions_with_repeats=sum(bool(r['repeat_tests']) for r in rows),
                terminal=Counter('null' if r['terminal'] is None else str(r['terminal']) for r in rows))


def report():
    inputs = {}
    output = []
    for h in (PREV,HOME):
        for f in sorted(h.glob('*/results.json')):
            plan = h/(f.parent.name+'-plan.json')
            for path in (f,plan):
                inputs[str(path.relative_to(ROOT))] = sha(path)
            design = read(plan)['episodes']
            rows = read(f)['rows']
            require([e['trial_id'] for e in design]==[r['trial_id'] for r in rows],'Missing attempts')
            output.extend(decision(e,r) for e,r in zip(design,rows))
    require(len(output)==len({r['trial'] for r in output}),'Overlapping sessions')
    lineage = HOME/'lineage.json'
    inputs[str(lineage.relative_to(ROOT))] = sha(lineage)
    source = read(lineage)['rows']
    require({r['trial']:r['terminal'] for r in output}=={r['trial']:r['reward'] for r in source}
            and len(output)==len(source),'Mismatch with delivery review')
    return dict(script=sha(__file__),inputs=inputs,scope='Published action summaries. Count repeated byte '
        'hashes only within one episode. Remaining public calls are not remaining total actions. '
        'No candidate relabeled from terminal or held-out data. No new solver or grading jobs.',
        totals=counts(output),by_final={s:counts([r for r in output if r['final_public']==s])
             for s in ['PASS','FAIL','INVALID','UNTESTED']},rows=output)


if __name__=='__main__':
    print(json.dumps(report(),indent=2))

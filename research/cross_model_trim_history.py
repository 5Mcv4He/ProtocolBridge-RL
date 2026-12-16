"""Reconstruct historical public signal counts for both arms without inventing delivery."""
import argparse
from collections import Counter
from pathlib import Path

from research.cross_model_checkpoint import HOME, dump, read, sha
from research.cross_model_v1 import campaign as c
from research.cross_model_v1.transport import digest, require, LIMITS
from task_families.probe_reduction_v1 import task, observed


def describe(grade,limit,width,n):
    if grade['category']=='invalid_submission':
        require(grade['reward'] is None and not grade['verification_complete'],'Unexpected invalid result')
        return dict(reason='invalid')
    require(grade['verification_complete'] and grade['checked']==n*(width+1)
            and grade['compile_exit']==grade['simulation_exit']==0,'Incomplete run')
    enough=grade['distinct_signatures']==width
    short=n==limit
    require(n>=limit or not enough,'Counterexample to minimum')
    require(grade['reward']==int(short and enough),'Unexpected diagnostic decision')
    return dict(reason='pass' if enough and short else 'length' if enough else
                'collision' if short else 'below_minimum' if n<limit else 'length_and_collision',
                length=n,distinct=grade['distinct_signatures'])


def analyze(base,old,entry,i):
    trial=old['episode'].split(':')[-1]
    key=trial.split('-')[1].upper()
    require(key in ('P','T') and trial.startswith('av4-') and Path(trial).name==trial,'Unknown arm')
    d=base/key/'runs'/trial
    module=observed if key=='P' else task
    z=read(d/'freeze.json')
    audit=module.check(d)
    g=module.bind(z)
    run=read(d/'result.json')
    require(audit['accepted'] and audit['trial_id']==trial and audit['new_model_or_eda_calls']==0 and
            audit['terminal_reward']==old['reward'] and run['task_id']==entry['task_id'] and
            old['initial']==entry['initial'] and old['spec']==entry['spec'] and old['trajectory'] and
            (z['model'],z['reasoning_effort'])==('deepseek-flash','off'),'Historical binding mismatch')
    budgets={k:z[v] for k,v in zip(LIMITS,('max_actions','max_requests','max_tests','max_output_tokens','max_trial_seconds'))}
    require(budgets==dict(LIMITS,tests=entry['public_tests']),'Unmatched budgets')
    width=len(task.controls(g.c))+1
    tests=[]
    for e in read(d/'session/trace.json'):
        if not e['executed'] or e['action'].get('tool')!='test':
            continue
        p=d/'session'/('public-%02d'%e['action_index'])
        obs=e['observation']
        h=sha(p/'candidate.json')
        r=task.replay(g,p,'public',h)
        require(r['source_sha256']==h==obs['source_sha256'] and r['category']==obs['category'],
                'Unmatched public test')
        payload=observed.observe(g,(p/'candidate.json').read_bytes(),r)
        require((obs.get('input_check')==payload if key=='P' else 'input_check' not in obs),
                'Counterfactual feedback in trace')
        tests.append(dict(step=e['action_index'],candidate=h,receipt=sha(p/'result.json'),
                          delivered=e['observation_delivered'],counts_seen=key=='P' and
                          e['observation_delivered'] and 'distinct' in payload,
                          **describe(r,g.limit,width,payload.get('length'))))
    require(len(tests)==audit['public_results_replayed'],'Missing test')
    final=None
    if run['submitted']:
        p=d/'session/terminal'
        h=sha(d/'session/submission/tests.json')
        r=task.replay(g,p,'terminal',h)
        require(r==run['terminal'] and r['source_sha256']==h,'Terminal replay mismatch')
        n=len(read(p/'candidate.json')) if r['verification_complete'] else None
        final=dict(source=h,receipt=sha(p/'result.json'),**describe(r,g.limit,width,n))
    return dict(line=i,trial=trial,plan=sha(d/'freeze.json'),condition=entry['condition'],
                feedback=z['feedback'],limit=g.limit,required=width,budget=budgets,tests=tests,
                terminal=final,reward=old['reward'],actions=audit['actions'])


def build(base):
    root=HOME/'registry'
    entries,matrix=c.inventory(root)
    records=c.lines(root/'history.jsonl')
    tasks={r['task_id']:r for r in entries.values() if r.get('runtime')==task.RUNNER and not r['alias']}
    by_task={}
    for i,row in enumerate(records,1):
        if row['task'] not in tasks or not row['episode'].split(':')[-1].startswith(('av4-t-','av4-p-')):
            continue
        entry=tasks[row['task']]
        r=analyze(base,row,entry,i)
        group=by_task.setdefault(row['task'],{})
        require(r['feedback'] not in group,'Duplicate historical row')
        group[r['feedback']]=r
    require(len(by_task)==4 and set(by_task)==set(tasks),'Incomplete panel')
    return dict(schema='historic-trim-signal-replay-v1',history=sha(root/'history.jsonl'),
                checker=sha(Path(__file__)),source='Archived historical SDK interactions and pin evidence',
                new_model_calls=0,new_eda_calls=0,groups=by_task,summary=summary(by_task))


def summary(groups):
    counts={}
    for name,pair in groups.items():
        require(set(pair)=={'public_counts','category'},'Missing arm')
        for key in ('budget','condition','limit','required'):
            require(pair['public_counts'][key]==pair['category'][key],'Unlike task conditions')
        for arm,row in pair.items():
            cts=counts.setdefault(arm,Counter())
            cts.update(trials=1,public=len(row['tests']),delivered_counts=sum(t['counts_seen'] for t in row['tests']),
                       unique_files=len(set(t['candidate'] for t in row['tests'])))
            for t in row['tests']:
                require(not t['counts_seen'] or (arm=='public_counts' and t['delivered'] and 'distinct' in t),
                        'Unexpected feedback exposure')
                cts['public_'+t['reason']]+=1
            cts['final_'+(row['terminal']['reason'] if row['terminal'] else 'missing')]+=1
    return counts


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args()
    file=HOME/'paired-study/history-trim.json'
    if args.archive:
        dump(file,build(args.archive))
    obj=read(file)
    require(obj['history']==sha(HOME/'registry/history.jsonl') and obj['checker']==sha(Path(__file__))
            and summary(obj['groups'])==obj['summary'],'Summary mismatch')
    print(obj['summary'])

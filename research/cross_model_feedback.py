"""Offline contrast of two public diagnostic arms on identical archived public executions."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
from environment.native_tools.package_batch import evidence_files
from environment.native_tools import run_v4
from scripts.activity_profiles_v4 import fifo,trim
from research.cross_model_v1 import transport
from research.cross_model_v1.episode import read,sha
from research.cross_model_v1.transport import require,digest
from environment.artifact_task.session_v4 import Session

BASE = Path('experiments/cross-model-v1')
ARMS = {'M':(fifo,'category'),'O':(fifo,'public_alarms'),
        'T':(trim,'category'),'P':(trim,'public_counts')}


def adapter(engine, grader, enriched):
    if not enriched:
        return Session
    require(engine in (fifo,trim),'Unknown observer')
    return engine.adapter(run_v4,grader.c if engine is fifo else grader).Session


def exercise(task,engine,grader,source,grade,provider,enriched):
    """Script read/edit/test + observe next public request. No service, submission or score."""
    name = task['file']
    files = Path('tasks')/task['task_id']
    def recorded(candidate,dest,role):
        require(role=='public' and sha(candidate)==grade['source_sha256'] and
                grade['evaluation_role']=='public','Unmatched receipt')
        return grade
    steps = [('read',dict(file='spec.md')),('read',dict(file=name)),
             ('edit',dict(file=name,content=source.decode())),('test',{})]
    observed = []
    def send(i,body,timeout):
        # Compare exactly what the adapter prepares, omitting only provider settings.
        common = {k:v for k,v in body.items() if k not in ('model','enable_thinking','thinking')}
        observed.append(digest(common))
        if i==5:
            require(body['messages'][-1]['role']=='tool','Missing public message')
            observed.append(json.loads(body['messages'][-1]['content']))
            return dict(id='end',model='fixture',choices=[dict(finish_reason='stop',message=dict(role='assistant'))])
        fn,args=steps[i-1]
        call = dict(type='function',id='call-'+str(i),function=dict(name=fn,arguments=json.dumps(args)))
        msg = dict(role='assistant',content=None,tool_calls=[call])
        return dict(id='call',model='fixture',choices=[dict(finish_reason='tool_calls',message=msg)])
    with TemporaryDirectory() as folder:
        work=Path(folder)
        for k,src,prop in [('spec.md',files/'spec.md','spec'),(name,files/'workspace'/name,'initial')]:
            require(sha(src)==task[prop],'Changed starter')
            (work/k).write_bytes(src.read_bytes())
        s=adapter(engine,grader,enriched)(dict(task_id=task['task_id'],deliverable=name),work,work/'session',recorded)
        stop=transport.solve(s,provider,send)
        require(stop=='stop' and len(observed)==6 and s.tests==1 and s.actions==4 and
                all(t['executed'] and t['observation_delivered'] for t in s.trace) and
                observed[-1]==s.trace[-1]['observation'],'Incomplete feedback path')
    return observed


def inspect(root):
    rows = {}
    tasks = {r['task_id']:r for r in (json.loads(s) for s in
             (BASE/'registry/entries.jsonl').read_text().splitlines())}
    stats=Counter()
    for group,(engine,arm) in ARMS.items():
        for path in sorted((root/group/'runs').glob('av4-?-??')):
            plan = read(path/'freeze.json')
            trial, = plan['trials']
            key=trial['task_id']
            cfg=tasks[key]
            require(plan['feedback']==arm and trial['trial_id']==path.name and path.name in cfg['historical_trials'],
                    'Wrong historical arm')
            seal=read(path/'completion.json')
            require(seal['evidence_files']==evidence_files(path) and seal['plan_sha256']==sha(path/'freeze.json'),
                    'Incomplete archive')
            g=(engine.task if arm=='category' else engine).bind(plan)
            observations=[]
            for event in read(path/'session/trace.json'):
                if event['action'].get('tool')!='test' or not event['executed']:
                    continue
                index=event['action_index']
                attempt=path/'session'/('public-%02d'%index)
                source=(attempt/'candidate.json').read_bytes()
                obs=event['observation']
                grade=engine.replay(g,attempt,'public',obs['source_sha256'])
                require(grade==read(attempt/'result.json') and grade['category']==obs['category'],'Drift')
                results = []
                for enhanced in (False,True):
                    a,b = [exercise(cfg,engine,g,source,grade,p,enhanced) for p in transport.MODELS]
                    require(a==b,'Different provider inputs')
                    results.append(a)
                plain,rich=results
                expected = rich if arm!='category' else plain
                require(plain[:4]==rich[:4] and {k:v for k,v in rich[-1].items() if k!='input_check'}==plain[-1]
                        and 'input_check' not in plain[-1] and expected[-1].get('input_check')==obs.get('input_check')
                        and expected[-1]['status']==obs['status'],'Non-feedback differences')
                change=plain[4]!=rich[4]
                require(change==('input_check'in rich[-1]),'Unexplained contrast')
                observations.append(dict(index=index,source=obs['source_sha256'],status=obs['status'],
                        historical_delivery=event['observation_delivered'],historical_hint='input_check' in obs,
                        changes_next_request=change,plain=plain[4],enriched=rich[4]))
                stats['public']+=1
                stats['changed']+=int(change)
                stats['with_hint_delivered']+=int('input_check'in obs and event['observation_delivered'])
            rows[path.name]=dict(task=key,arm=arm,observations=observations)
    require(len(rows)==16 and len({r['task'] for r in rows.values()})==6,'Incomplete study')
    return dict(scope='Scripted public-message replay only. No new scores or service calls. '
                      'Historical delivery flags belong only to original arms.',
                source=sha(__file__),totals=stats,runs=rows)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    result=inspect(args.archive)
    with args.output.open('x') as f:
        json.dump(result,f,indent=2)
        f.write('\n')
    print(result['totals'])

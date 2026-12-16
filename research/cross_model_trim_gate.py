"""Requalify two distinct failed-probe starts under the original minimum and fault bank."""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json
import time

from research.cross_model_trim_starts import PROOF, inventory, material, qualify, ex
from research.cross_model_v1 import campaign as c
from research.cross_model_v1.episode import read,sha,save
from research.cross_model_v1.transport import require
from task_families.probe_reduction_v1 import task

TRIALS=('av4-t-00','av4-p-01')
ROOT=PROOF.parent
SOURCES=[Path(__file__).with_name('cross_model_trim_'+s+'.py') for s in ('gate','starts','history','paths')]


def bind(trial,bundle,folder):
    info=material(trial,folder)
    require(info==read(ROOT/'trim-starts.json')['results'][trial],'Unqualified origin')
    parent=bundle['activities'][info['base']]
    original=task.bind(parent)
    require(original.limit==info['minimum'] and original.initial==read(Path('tasks')/info['base']/'workspace/tests.json')
            and info['identity']=='restricted_candidate','Parent drift')
    g=task.Trim(dict(contract=original.c),read(folder/'tests.json'),parent['config'],original.selector)
    require(g.limit==original.limit and g.sources==original.sources and g.goal==original.goal,
            'Changed function')
    return info,g


def cases(trial,bundle,folder):
    info,grader=bind(trial,bundle,folder)
    full,wins,classes=qualify(info['base'])
    by_seq={json.dumps(rows):classes[k] for k,rows in ex.subsequences(full)}
    width=len(task.controls(grader.c))+1
    samples={'long':((folder/'tests.json').read_bytes(),0)}
    for _,seq in ex.subsequences(grader.initial):
        if len(seq)==grader.limit:
            y=int(by_seq[json.dumps(seq)]==width)
            samples.setdefault('enough' if y else 'collision',(json.dumps(seq).encode(),y))
    # A valid input in the old task must now fail the narrower deletion rule.
    samples['old_capture']=(json.dumps(full).encode(),None)
    require(set(samples)=={'long','enough','collision','old_capture'},'Missing contrast')
    return info,grader,samples


def plan(bundle,policy):
    require(inventory()==read(ROOT/'trim-starts.json') and sha(bundle)==read(policy)['bindings'],
            'Wrong source bundle')
    checks=[]
    for trial in TRIALS:
        with TemporaryDirectory() as tmp:
            info,_,samples=cases(trial,read(bundle),Path(tmp)/'starter')
            for role in ('public','terminal'):
                for label in ('long','collision','enough','old_capture'):
                    raw,target=samples[label]
                    checks.append(dict(trial=trial,role=role,label=label,source=sha256(raw).hexdigest(),target=target))
    return dict(schema='continued-probes-v1',policy=sha(policy),origins=sha(ROOT/'trim-starts.json'),
                methods={p.name:sha(p) for p in SOURCES},checks=checks,model_calls=0,
                max_industrial_jobs=12,concurrency=1,launch_window_seconds=900,
                stop='No new launch on timeout, incomplete evidence, unexpected decision or source drift.')


def gate(home,folder,bundle,monitor):
    policy=home/'paired-policy.json'
    freeze=folder/'plan.json'
    cfg=read(policy)
    spec=read(freeze)
    require(plan(bundle,policy)==spec and c.code()==cfg['source_files'] and c.unchanged(cfg),'Plan drift')
    capacity=c.resource_check(monitor,cfg)
    with c.exclusive(home/'primary'),c.exclusive(folder):
        epoch=folder/'start.json'
        if not epoch.exists():
            save(epoch,dict(time=time.time(),plan=sha(freeze)))
        start=read(epoch)
        results=[]
        archives=set()
        for i,job in enumerate(spec['checks']):
            role=job['role']
            dest=folder/f'control-{i:02d}'
            with TemporaryDirectory() as tmp:
                info,g,samples=cases(job['trial'],read(bundle),Path(tmp)/'starter')
                raw,y=samples[job['label']]
                require(sha256(raw).hexdigest()==job['source'] and y==job['target'],'Changed case')
                if not dest.exists():
                    require(time.time()<min(start['time']+spec['launch_window_seconds'],
                            *[q['deadline_utc_seconds'] for q in cfg['providers'].values()])
                            and sha(freeze)==start['plan'] and all(sha(p)==spec['methods'][p.name] for p in SOURCES)
                            and sha(bundle)==cfg['bindings'] and sha(policy)==spec['policy']
                            and c.code()==cfg['source_files'],'Stop before starting control')
                    capacity(dict(kind='activity',public_tests=4,domain='apb'))
                    dest.mkdir()
                    (dest/'tests.json').write_bytes(raw)
                    g.grade(dest/'tests.json',dest/'run',role)
                require(sha(dest/'tests.json')==job['source'],'Unbound candidate')
                result=task.replay(g,dest/'run',role,job['source'])
                require(result['reward']==y and result['verification_complete']==(y is not None)
                        and result['evaluation_role']==role and result['source_sha256']==job['source'],
                        'Wrong grade')
                if y is None:
                    require(result['category']=='invalid_submission' and 'compile_exit' not in result,'Scope bypass')
                else:
                    width=2+len(task.controls(g.c))
                    require(result['compile_exit']==result['simulation_exit']==0 and
                            result['checked']==width*len(json.loads(raw)) and
                            (result['distinct_signatures']==width-1)==(job['label']!='collision')
                            and result['evidence_sha256'] not in archives,'Missing activity')
                    archives.add(result['evidence_sha256'])
                metrics={k:result[k] for k in ('compile_seconds','simulation_seconds','wall_seconds','checked',
                            'distinct_signatures','vcs','category','reward','evidence_sha256') if k in result}
                results.append(dict(**job,metrics=metrics,receipt=sha(dest/'run/result.json')))
                print(i,job['trial'],job['label'],result['category'],flush=True)
        require(len(archives)==spec['max_industrial_jobs'],'Wrong count')
        return dict(schema='continued-probes-controls-v1',plan=start['plan'],results=results,
                    scope='Functional contrasts only. Separate native qualification required.')

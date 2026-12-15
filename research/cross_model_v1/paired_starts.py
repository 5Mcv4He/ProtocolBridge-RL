"""Two paired deletion starts. Trusted synthetic calls only in the acceptance routine."""
from pathlib import Path
import json
from task_families.fifo_subset_v1 import pairs
from . import episode
from .transport import require, digest, payload


def bind(condition,root,config,selector):
    plan = pairs.read(pairs.PLAN)
    require(pairs.read(pairs.PROOF)['plan']==pairs.sha(pairs.PLAN) and condition in plan['cases']
            and pairs.sha(pairs.__file__)==plan['sources']['task_families/fifo_subset_v1/pairs.py'],
            'Unknown start or production rule')
    z,_,_,source,rows = pairs.scope.parent('detect')
    require(pairs.sha(config)==z['config_sha256'] and pairs.sha(selector)==z['reserved_commitment'],
            'Different reserve or environment')
    folder = Path(root)/condition
    files={'spec.md':folder/'spec.md','tests.json':folder/'workspace/tests.json'}
    original = [rows[i-1] for i in plan['match']['sequence'][condition]]
    meta = pairs.read(folder/'origin.json')
    require(pairs.sha(files['tests.json'])==plan['cases'][condition]['original']['source'] and
            files['tests.json'].read_bytes()==pairs.data(original) and
            meta['condition']==condition and meta['origin']==pairs.sha(source) and meta['plan']==pairs.sha(pairs.PLAN),
            'Wrong source')
    _,materials,_,_ = pairs.scope.material('detect')
    target=materials['spec.md'].replace('The original file already separates every device',
                                       'The original file already detects every listed defect')
    require(files['spec.md'].read_bytes()==target.encode(),'Wrong task')
    g=pairs.scope.Reduction('detect',z,original,config,pairs.read(selector)['bit'])
    g.sources.update(plan['sources'])
    return dict(task_id='paired_fifo_'+condition,deliverable='tests.json'),files,g,pairs.scope.replay


def exercise(condition,root,config,selector,dest,monitor):
    """Deliberately supply a bad reordering, a one-deletion attempt and then a minimum."""
    task,files,grader,check=bind(condition,root,config,selector)
    plan=pairs.read(pairs.PLAN)
    initial=pairs.read(files['tests.json'])
    cases={name:pairs.data(rows).decode() for name,rows,_,_ in
           pairs.controls(initial,plan['match']['sites'])}
    name=next(n for n in cases if n.startswith('remove_'))
    order=['reorder',name,'both']
    def edit(key):
        return 'edit',dict(file='tests.json',content=cases[key])
    batches=[[('read',dict(file='spec.md')),('read',dict(file='tests.json'))]]
    for key in order:
        batches.append([edit(key),('test',{})])
    batches.append([('submit',{}),edit('reorder')])
    def fixture(step,body,timeout):
        calls=[dict(type='function',id=f'fixture-{step}-{i}',function=dict(name=n,arguments=json.dumps(fields)))
               for i,(n,fields) in enumerate(batches[step-1])]
        response=dict(id='fixture',model='fixture',usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2),
                      choices=[dict(finish_reason='tool_calls',message=dict(role='assistant',content=None,tool_calls=calls))])
        other=payload('qwen',body['messages'],'tests.json')
        require(body['tools']==other['tools'] and body['max_tokens']==other['max_tokens'],'Unequal tool contract')
        episode.save(dest/f'api-{step:02d}.json',dict(request=body,response=response))
        return response
    if not dest.exists():
        monitor()
        dest.mkdir()
        episode.run(dest,task,files,grader,'deepseek',fixture)
    r=episode.review(dest,task,files,grader,'deepseek',check)
    require(r['server_models']==['fixture'] and r['actions']==9 and r['tests']==3 and
            r['submitted'] and r['reward']==1 and r['source']==plan['cases'][condition]['both']['source'],
            'Wrong terminal or post-submit effect')
    trace=pairs.read(dest/'session/trace.json')
    require([e['observation']['status'] for e in trace if e['action']['tool']=='test']==['INVALID','FAIL','PASS']
            and all(e['observation_delivered'] for e in trace[:-1]) and not trace[-1]['observation_delivered'],
            'Lost receipt or wrong sequence')
    grades=[pairs.read(dest/path/'result.json') for path in
            ['session/public-06','session/public-08','session/terminal','reserved']]
    require([g['evaluation_role'] for g in grades]==['public','public','terminal','heldout']
            and all(g['verification_complete'] and g['simulation_exit']==g['compile_exit']==0 for g in grades)
            and (grades[0]['detected']==4)==(condition=='separable') and
            all(g['source_sha256']==r['source'] for g in grades[1:]),'Unverified activity')
    return dict(spec=pairs.sha(files['spec.md']),initial=pairs.sha(files['tests.json']),final=r['source'],
                actions=r['actions'],public_one_removal_hits=grades[0]['detected'],terminal=r['reward'],
                distinct_archives=[g['evidence_sha256'] for g in grades],
                compile_seconds=sum(g['compile_seconds'] for g in grades),
                simulation_seconds=sum(g['simulation_seconds'] for g in grades))

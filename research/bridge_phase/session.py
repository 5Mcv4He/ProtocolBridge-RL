"""Bind the checker task to the existing four tools. Scripted acceptance invokes no API."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from research.cross_model_v1 import episode
from research.cross_model_v1.episode import read,sha,save
from research.cross_model_v1.transport import require
from .checker import Grader
from .generate import STARTS,controls,development,generate,independent_schedule,qualify


def review(grader,folder,role,h):
    r=read(folder/'result.json')
    require(r['evaluation_role']==role and r['source_sha256']==h,'Wrong receipt')
    if role=='public':
        session=folder.parent
        n=int(folder.name.split('-')[1])
        files=[p for p in session.glob('candidate-*.json') if int(p.stem.split('-')[1])<n]
        src=max(files) if files else session.parent/'starter/checker.json'
    else:
        src=(folder.parent if role=='terminal' else folder.parent/'session')/'submission/checker.json'
    require(sha(src)==h,'Mismatched file')
    with TemporaryDirectory() as tmp:
        require(grader.grade(src,Path(tmp)/'grade',role)==r,'Independent grading drift')
    return r


def scripted(folder,name,seed):
    folder.mkdir(parents=True)
    info=generate(folder/'starter',name)
    task=info['task']
    grader=Grader(development(),independent_schedule(seed))
    files={k:folder/'starter'/k for k in ('spec.md','checker.json')}
    good=json.dumps(controls()['legal'])
    steps=[('read',dict(file='spec.md')),('read',dict(file='checker.json')),
           ('test',{}),('edit',dict(file='checker.json',content='{}')),('test',{}),
           ('edit',dict(file='checker.json',content=good)),('test',{}),('submit',{})]
    def fixture(i,body,timeout):
        tool,args=steps[i-1]
        call=dict(id=f'fixture-{i}',type='function',function=dict(name=tool,arguments=json.dumps(args)))
        response=dict(id=f'fixture-{i}',model='fixture',choices=[dict(finish_reason='tool_calls',
                      message=dict(role='assistant',content=None,tool_calls=[call]))],
                      usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))
        save(folder/f'api-{i:02d}.json',dict(request=body,response=response))
        return response
    episode.run(folder,task,files,grader,'deepseek',fixture)
    result=episode.review(folder,task,files,grader,'deepseek',review)
    trace=read(folder/'session/trace.json')
    observed=[a['observation']['status'] for a in trace if a['action']['tool']=='test']
    require(observed==['FAIL','INVALID','PASS'] and result['submitted'] and result['reward']==1
            and read(folder/'reserved.json')['reward']==1 and result['source']==trace[-2]['observation']['source_sha256'],
            'Broken checker delivery')
    return dict(task=task['task_id'],public=observed,terminal=result['reward'],submitted=result['source'],
                actions=result['actions'],model_starts=0)


def acceptance(seed):
    result=qualify(seed)
    with TemporaryDirectory() as tmp:
        result['scripted']=[scripted(Path(tmp)/name,name,seed) for name in STARTS]
    result['session']=sha(__file__)
    return result

"""Exercise native calls and regrade the exact bytes used by each role, without a model request."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from research import cross_model_witness as task
from research.cross_model_v1 import episode
from research.cross_model_v1.episode import read,save,sha
from research.cross_model_v1.transport import require


def replay(grader,folder,role,h):
    actual = read(folder/'result.json')
    if role=='public':
        n=int(folder.name.split('-')[1])
        edits=[p for p in folder.parent.glob('candidate-*.json') if int(p.stem.split('-')[1])<n]
        src=max(edits) if edits else folder.parent.parent/'starter/witness.json'
    else:
        src=(folder.parent if role=='terminal' else folder.parent/'session')/'submission/witness.json'
    require(sha(src)==h,'Changed witness')
    with TemporaryDirectory() as tmp:
        require(grader.grade(src,Path(tmp)/'replay',role)==actual,'Changed witness result')
    return actual


def fixture(folder):
    info=task.produce(folder/'starter')
    files={k:folder/'starter'/k for k in info['inputs']}
    grade=task.Grader()
    p,a,b=task.minimal_pairs(grade.tables[0])[0]
    calls=[('read',dict(file='spec.md')),('read',dict(file='witness.json')),('test',{}),
           ('edit',dict(file='witness.json',content='{}')),('test',{}),
           ('edit',dict(file='witness.json',content=json.dumps(dict(prefix=p,false_alarm=a,miss=b)))),
           ('test',{}),('submit',{})]
    def send(i,body,timeout):
        name,params=calls[i-1]
        call=dict(id=f'test-{i}',type='function',function=dict(name=name,arguments=json.dumps(params)))
        response=dict(id=f'test-{i}',model='fixture',choices=[dict(finish_reason='tool_calls',
                      message=dict(role='assistant',content=None,tool_calls=[call]))],
                      usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))
        save(folder/f'api-{i:02d}.json',dict(request=body,response=response))
        return response
    episode.run(folder,task.TASK,files,grade,'deepseek',send)
    audit=episode.review(folder,task.TASK,files,grade,'deepseek',replay)
    trace=read(folder/'session/trace.json')
    seen=[e['observation']['status'] for e in trace if e['action']['tool']=='test' and e['observation_delivered']]
    require(seen==['FAIL','INVALID','PASS'] and audit['submitted'] and audit['reward']==1
            and audit['source']==trace[-2]['observation']['source_sha256']
            and read(folder/'reserved.json')['reward']==1,'Broken witness episode')
    return dict(public=seen,actions=audit['actions'],model_starts=0,runner=sha(__file__))


def qualify():
    with TemporaryDirectory() as tmp:
        return dict(task.controls(),scripted=fixture(Path(tmp)))


if __name__=='__main__':
    import sys
    task.dump(Path(sys.argv[1]),qualify())

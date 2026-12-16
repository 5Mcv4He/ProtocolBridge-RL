"""Exercise the real bounded simulator on a scripted public-only edit sequence."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from research.cross_model_v1 import episode
from research.cross_model_v1.episode import read,save,sha
from research.cross_model_v1.transport import require
from research import cross_model_word_tests as word


def replay(grader,folder,role,h):
    result=read(folder/'result.json')
    if role=='public':
        step=int(folder.name.split('-')[1])
        edits=[f for f in folder.parent.glob('candidate-*.json') if int(f.stem.split('-')[1])<step]
        src=max(edits) if edits else folder.parent.parent/'starter/writes.json'
    else:
        src=(folder.parent if role=='terminal' else folder.parent/'session')/'submission/writes.json'
    require(sha(src)==h,'Unexpected data')
    with TemporaryDirectory() as tmp:
        require(grader.grade(src,Path(tmp)/'replay',role)==result,'Pin observation changed')
    return result


def acceptance(compiler,runtime):
    bank=read(word.ROOT/'word-controls.json')
    require(bank==word.controls(compiler,runtime),'Changed control bank')
    grader=word.Grader(compiler,runtime)
    calls=[('read',dict(file='spec.md')),('read',dict(file='writes.json')),('test',{}),
           ('edit',dict(file='writes.json',content='[[0,0],[false,2]]')),('test',{}),
           ('edit',dict(file='writes.json',content='[[7,2],[0,0],[511,2]]')),('test',{}),('submit',{})]
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        material=word.material(root/'starter')
        require(material==bank['materials'],'Wrong starting inputs')
        files={f:root/'starter'/f for f in material['visible']}
        def send(i,body,timeout):
            name,params=calls[i-1]
            call=dict(id=f'test-{i}',type='function',function=dict(name=name,arguments=json.dumps(params)))
            response=dict(id=f'test-{i}',model='fixture',choices=[dict(finish_reason='tool_calls',
                          message=dict(role='assistant',content=None,tool_calls=[call]))],
                          usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))
            save(root/f'api-{i:02d}.json',dict(request=body,response=response))
            return response
        episode.run(root,word.TASK,files,grader,'qwen',send)
        result=episode.review(root,word.TASK,files,grader,'qwen',replay)
        trace=read(root/'session/trace.json')
        tests=[x['observation'] for x in trace if x['action']['tool']=='test' and x['observation_delivered']]
        statuses=[x['status'] for x in tests]
        require(statuses==['FAIL','INVALID','PASS'] and result['reward']==1 and result['submitted']
                and tests[-1]['source_sha256']==result['source'] and read(root/'reserved.json')['reward']==1,
                'Scripted solving failed')
        return dict(schema='word-native-check-v1',source=sha(__file__),model_starts=0,
                    bank=sha(word.ROOT/'word-controls.json'),actions=result['actions'],public=statuses,
                    submitted=result['source'],terminal=result['reward'])


if __name__=='__main__':
    import sys
    word.dump(Path(sys.argv[1]),acceptance(['iverilog'],['vvp']))

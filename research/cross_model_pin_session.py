"""Independent run and replay gate for the sampled RFFE checker repair."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from research.cross_model_v1 import episode, exchange
from research.cross_model_v1.episode import read, save, sha
from research.cross_model_v1.transport import require, MODELS
from research import cross_model_pin_checker as pin


def replay(grader,folder,role,h):
    if role=='public':
        step=int(folder.name.split('-')[1])
        edits=[p for p in folder.parent.glob('candidate-*.sv') if int(p.stem.split('-')[1])<step]
        src=max(edits) if edits else folder.parent.parent/'starter/accept.sv'
    else:
        src=(folder.parent if role=='terminal' else folder.parent/'session')/'submission/accept.sv'
    require(sha(src)==h,'Different delivered expression')
    result=read(folder/'result.json')
    with TemporaryDirectory() as tmp:
        require(grader.grade(src,Path(tmp)/'run',role)==result,'Different signal judgments')
    return result


def qualify(compiler,runtime):
    bank=pin.ROOT/'pin-controls.json'
    controls=pin.controls(compiler,runtime)
    require(controls==read(bank),'Pin bank mismatch')
    results={}
    for provider in MODELS:
        grader=pin.Grader(compiler,runtime)
        calls=[('read',dict(file='spec.md')),('read',dict(file='accept.sv')),('test',{}),
               ('edit',dict(file='accept.sv',content='pin;')),('test',{}),
               ('edit',dict(file='accept.sv',content=pin.ALT)),('test',{}),('submit',{})]
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            material=pin.material(root/'starter')
            save(root/'plan.json',dict(scripted=True,material=material))
            require(material==controls['materials'],'Wrong checker starter')
            files={f:root/'starter'/f for f in material['visible']}
            def send(i,body,timeout):
                name,params=calls[i-1]
                call=dict(id=f'test-{i}',type='function',function=dict(name=name,arguments=json.dumps(params)))
                response=dict(id=f'test-{i}',model=MODELS[provider],choices=[dict(finish_reason='tool_calls',
                              message=dict(role='assistant',content=None,tool_calls=[call]))],
                              usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))
                save(root/f'api-{i:02d}.json',dict(request=body,response=response,started=i,ended=i+0.5))
                return response
            episode.run(root,pin.TASK,files,grader,provider,send)
            result=episode.review(root,pin.TASK,files,grader,provider,replay)
            trace=read(root/'session/trace.json')
            tests=[x['observation'] for x in trace if x['action']['tool']=='test' and x['observation_delivered']]
            statuses=[x['status'] for x in tests]
            require(statuses==['FAIL','INVALID','PASS'] and result['reward']==1 and result['submitted']
                    and tests[-1]['source_sha256']==result['source'] and read(root/'reserved.json')['reward']==1,
                    'Scripted qualification failed')
            projection=exchange.project(root,'scripted-pin',pin.TASK,provider,result,starter=files['accept.sv'])
            exchange.replay(projection)
            results[provider]=dict(actions=result['actions'],public=statuses,submitted=result['source'],
                                   terminal=result['reward'])
    return dict(schema='rffe-pin-scripted-v1',source=sha(__file__),model_starts=0,
                controls=sha(bank),scripted_interfaces=results)


if __name__=='__main__':
    import sys
    pin.dump(Path(sys.argv[1]),qualify(['iverilog'],['vvp']))

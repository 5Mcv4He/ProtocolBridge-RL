"""Scripted qualification only. Neither service receives requests."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research import cross_model_first_transfer as task
from research.cross_model_v1 import episode, exchange
from research.cross_model_v1.episode import read, save, sha
from research.cross_model_v1.transport import MODELS, require


def replay(grader, folder, role, h):
    if role=='public':
        step = int(folder.name.split('-')[1])
        edits = [p for p in folder.parent.glob('candidate-*.sv') if int(p.stem.split('-')[1])<step]
        src = max(edits) if edits else folder.parent.parent/'starter/bridge.sv'
    else:
        src = (folder.parent if role=='terminal' else folder.parent/'session')/'submission/bridge.sv'
    require(sha(src)==h, 'Wrong replay version')
    result = read(folder/'result.json')
    with TemporaryDirectory() as tmp:
        require(grader.grade(src,Path(tmp)/'run',role)==result, 'Changed observations')
    return result


def qualify(directory, compiler, runtime):
    bank = directory/'first-transfer.json'
    report = read(bank)
    task.verify(directory,report)
    require(report==task.study(directory,compiler,runtime), 'Control execution changed')
    grader = task.Grader(directory,compiler,runtime)
    source = task.parent(directory)
    corrected = task.render(source,dict(reset=1,stall=3,address=1))
    calls = [('read',dict(file='spec.md')), ('read',dict(file='bridge.sv')), ('test',{}),
             ('edit',dict(file='bridge.sv',content=source+'\n')), ('test',{}),
             ('edit',dict(file='bridge.sv',content=corrected)), ('test',{}), ('submit',{})]
    results = {}
    for provider in MODELS:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            material = task.material(directory,root/'starter')
            require(material==report['materials'],'Changed starter')
            save(root/'plan.json',dict(scripted=True,material=material))
            files = {f:root/'starter'/f for f in material['visible']}

            def send(i,body,timeout):
                name,params = calls[i-1]
                call = dict(id=f'check-{i}',type='function',function=dict(name=name,arguments=json.dumps(params)))
                message = dict(role='assistant',content=None,tool_calls=[call])
                response = dict(id=call['id'],model=MODELS[provider],
                                choices=[dict(finish_reason='tool_calls',message=message)],
                                usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))
                save(root/f'api-{i:02d}.json',dict(request=body,response=response,started=i,ended=i+0.5))
                return response

            episode.run(root,task.TASK,files,grader,provider,send)
            result = episode.review(root,task.TASK,files,grader,provider,replay)
            trace = read(root/'session/trace.json')
            tests = [x['observation'] for x in trace if x['action']['tool']=='test' and x['observation_delivered']]
            statuses = [x['status'] for x in tests]
            require(statuses==['FAIL','INVALID','PASS'] and result['reward']==1 and result['submitted']
                    and tests[0]['source_sha256']==task.DIGEST and tests[-1]['source_sha256']==result['source']
                    and read(root/'reserved.json')['reward']==1,'Scripted qualification failed')
            projection = exchange.project(root,'scripted-first',task.TASK,provider,result,starter=files['bridge.sv'])
            exchange.replay(projection)
            results[provider] = dict(actions=result['actions'],public=statuses,submitted=result['source'],
                                     terminal=result['reward'])
    return dict(schema='first-transfer-scripted-v1',source=sha(__file__),model_starts=0,
                controls=sha(bank),scripted_interfaces=results)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',type=Path,default=task.HOME/'paired-study')
    args = parser.parse_args()
    task.dump(args.directory/'first-session.json',qualify(args.directory,['iverilog'],['vvp']))

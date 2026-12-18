"""Scripted open-tool qualification on public controls. Does not call a hosted service."""
import argparse
from pathlib import Path
import json

from task_families.uart_spool_v1 import campaign as cp
from task_families.uart_spool_v1.generate import generate,source
from .intervention import start,Limits,sha,require,save
from .workbench import Bench, queue_lint


def verify(c,folder,prefix):
    folder.mkdir(parents=True)
    meta=generate(c,folder/'start')
    files={name:folder/'start'/name for name in ('spec.md','queue.sv')}
    good=source(c,shift=True)
    bad=source(c,'policy')
    def grade(path,out,role):
        require(path.read_text()==good,'Unexpected source for scripted control')
        info=cp.prepare(c,'shift',out)
        require(sha(path)==info['source'],'Stale source')
        builds,runs=cp.local(prefix)(out,info,True)
        cp.validate(c,'shift',dict(**info,builds=builds,runs=runs,reuse=True))
        save(out/'runs.json',runs)
        return dict(source_sha256=sha(path),reward=1,category='pass',evaluation_role=role)
    limits=Limits(tests=2,status=True,public_compiles=4)
    s=start(folder,meta,files,grade,limits)
    controller=Bench(s,lambda text:queue_lint(text,prefix))
    prior=[]

    def call(name,**args):
        i=s.actions+1
        q=dict(kind='model_request',call_id='request-'+str(i),request_index=i,prior_tool_results=prior)
        require(not controller.dispatch(q)['stop'],'Denied scripted step')
        controller.response_received(dict(type='assistant/message',seq=i,data=dict(turn=1,step=i)))
        call_id=str(i)
        r=controller.dispatch(dict(kind='tool_request',call_id=call_id,name=name,arguments=json.dumps(args)))
        obs=r['observation']
        if not r['stop']:
            controller.returned(call_id)
            prior.append(dict(call_id=call_id,text_sha256=controller.calls[-1]['observation_text_sha256']))
        return obs

    require(call('history')['status']=='REJECTED','Before read')
    call('read',file='spec.md')
    call('read',file='queue.sv')
    require(call('restore',revision=5)['status']=='REJECTED','Prior session leak')
    call('edit',file='queue.sv',content=good)
    require(call('lint')['diagnostic']=='ELABORATED','Lint false rejection')
    require(call('test')['status']=='PASS','Valid queue rejected')
    call('edit',file='queue.sv',content=bad)
    require(call('diff',revision=5)['diff'] and set(call('history')['revisions'])=={'0','5','8'},
            'Wrong prior file')
    call('edit',file='queue.sv',content=bad.replace('endmodule','assign = ; endmodule'))
    require(call('lint')['diagnostic']=='DIAGNOSTIC','Compiler did not reject malformed source')
    require(call('lint')['reason']=='compile_limit','Over budget compiler')
    require(call('restore',revision=True)['status']=='REJECTED','Boolean coercion')
    require(call('restore',revision=5,file='elsewhere')['status']=='REJECTED','Extra field accepted')
    require(call('restore',revision=5)['workspace']['current_public_result']=='PASS','Lost test result')
    require(call('test')['status']=='PASS','Restored version drift')
    require(call('submit')['status']=='SUBMITTED','Not submitted')
    require(all(row['observation_delivered'] for row in s.trace[:-1]) and s.edits==4,'History drift')
    result=s.finalize(True)
    require(result['reward']==1 and s.tests==2 and result['source_sha256']==sha(s.out/'candidate-05.sv'),
            'Submission changed')
    return dict(task=c.key,mode='scripted-public-controls',model_starts=0,
                actions=s.actions,tests=s.tests,lint=controller.checks,simulation_runs=6,
                public_compile_slots=s.tests+controller.checks,source=result['source_sha256'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--prefix',type=Path)
    args=parser.parse_args()
    for c in cp.TASKS:
        print(json.dumps(verify(c,args.output/c.key,args.prefix)))

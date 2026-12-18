"""Compare direct dispatch and the installed native SDK on the same public UART controls."""
import argparse
import json
from pathlib import Path
from threading import Thread
from time import monotonic

from .intervention import api,arm,start,require,save,sha
from task_families.uart_spool_v1 import campaign as cp
from task_families.uart_spool_v1.generate import TASKS,generate,source


def sequence(c):
    actions=[('read',dict(file='spec.md')),('read',dict(file='queue.sv')),
             ('edit',dict(file='queue.sv',content=source(c,'flush'))),('test',{}),
             ('edit',dict(file='queue.sv',content=source(c,shift=True))),('test',{}),('submit',{})]
    return [dict(type='tool-call',id='c'+str(i),name=n,arguments=json.dumps(a))
            for i,(n,a) in enumerate(actions)]


def sdk(calls,handle,root):
    """Run the SDK tool executor only. All payloads are fixed project controls."""
    from importlib.metadata import version
    import os
    import socket
    from tempfile import TemporaryDirectory
    from deepseek_harness import DeepSeekHarness
    require(os.environ.get('DEEPSEEK_API_KEY')=='mechanism-only','Run in a clean, keyless environment')
    module=Path('environment/native_tools/tools_v5.mjs').resolve()
    installed={k:version(k) for k in ('deepseek-harness-sdk','deepseek-harness-runtime-bin')}
    require(set(installed.values())=={'0.2.2rc2'},'Different SDK version')
    installed['plugin']=sha(module)
    with TemporaryDirectory(dir='/tmp') as temp, socket.socket(socket.AF_UNIX) as sock:
        work=Path(temp)
        ready=work/'ready'
        addr=str(work/'tools.sock')
        sock.bind(addr)
        sock.listen()
        sock.settimeout(45)
        def process():
            for _ in calls:
                conn,_=sock.accept()
                with conn,conn.makefile('rwb') as pipe:
                    conn.settimeout(30)
                    record=json.loads(pipe.readline(262145))
                    pipe.write((json.dumps(handle(record))+'\n').encode())
                    pipe.flush()
        plugin=dict(id='pb-native-tools',name=str(module),inject=['tools'],
                    config=dict(socket=addr,ready=str(ready),filename='queue.sv',
                                max_model_requests=20,mechanism_calls=calls))
        patch=work/'patch.json'
        save(patch,[{'id':k,'disabled':True} for k in
                    ('persistent-bash','persistent-pwsh','tool-fs','tool-working-directory','llm-retry')]
                    +[dict(id='session-log-deepseek',config=dict(enabled=False)),dict(insert=[plugin])])
        server=Thread(target=process,daemon=True)
        server.start()
        with DeepSeekHarness(cwd=temp,dsh_home=str(work/'dsh'),profile='sdk-minimal',
                provider='deepseek-official',model='deepseek-flash',reasoning_effort='off',
                max_tokens=1200,patches=(str(patch),),initialize_timeout_seconds=90,
                request_timeout_seconds=90):
            server.join(timeout=30)
            require(not server.is_alive() and json.loads(ready.read_text())['names']==
                    ['edit','read','submit','test'],'Incomplete SDK')
            result=json.loads((work/'ready.mechanism.json').read_text())
            require(result['concluded'] and len(result['results'])==len(calls),'Missing tool replies')
            for call,r in zip(calls,result['results']):
                require(call['id']==r['callId'] and not r['result']['isError']
                        and len(r['result']['content'])==1,'SDK result drift')
            save(root/'sdk.json',result)
    return installed


def run(folder,prefix):
    c=TASKS[0]
    meta=generate(c,folder/'start')
    files={name:folder/'start'/name for name in ('spec.md','queue.sv')}
    calls=sequence(c)
    def grade(path,dest,role):
        label={source(c,'flush'):'flush',source(c,shift=True):'shift'}[path.read_text()]
        info=cp.prepare(c,label,dest)
        require(sha(path)==info['source'],'Unexpected source')
        build,runs=cp.local(prefix)(dest,info,True)
        cp.validate(c,label,dict(**info,builds=build,runs=runs,reuse=True))
        save(dest/'execution.json',dict(builds=build,runs=runs))
        ok=all(x['observation']['status']=='pass' for x in runs)
        return dict(reward=int(ok),category='pass' if ok else 'transition_mismatch',
                    source_sha256=sha(path),evaluation_role=role)
    reference=None
    for name in ('direct','sdk'):
        root=folder/name
        root.mkdir()
        session=start(root,meta,files,grade,arm(4,'A'))
        controller=api.Controller(session)
        def handle(packet):
            action=calls[len(controller.calls)]
            require(packet['name']==action['name'] and packet['arguments']==action['arguments']
                    and packet['call_id']==action['id'],'Call changed')
            return controller.dispatch(packet)
        begin=monotonic()
        installed=None
        if name=='direct':
            for call in calls:
                handle(dict(kind='tool_request',name=call['name'],arguments=call['arguments'],call_id=call['id']))
        else:
            installed=sdk(calls,handle,root)
            actual=json.loads((root/'sdk.json').read_text())['results']
            require([json.loads(x['result']['content'][0]['text']) for x in actual]==
                    [r['observation'] for r in session.trace],'SDK feedback drift')
        result=session.finalize(True)
        statuses=[x['observation'].get('status') for x in session.trace]
        require(statuses==[None,None,'EDITED','FAIL','EDITED','PASS','SUBMITTED']
                and result['reward']==1 and sha(session.out/'candidate-05.sv')==result['source_sha256'],
                'Unexpected trajectory')
        if reference is not None:
            require(reference==session.trace,'Different trace')
        reference=session.trace
        yield dict(adapter=name,model_starts=0,observations=statuses,trace=api.digest(session.trace),
                   task=c.key,terminal=result,seconds=monotonic()-begin,installed=installed)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--prefix',type=Path)
    args=p.parse_args()
    args.output.mkdir(exist_ok=False)
    for row in run(args.output,args.prefix):
        print(json.dumps(row),flush=True)

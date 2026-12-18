"""UART queue repair and bounded public first-difference feedback, separate from the budget trial."""
from dataclasses import asdict
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time

from . import intervention as v
from .audit import fingerprint,require
from .challenge import simulate
from .extension import composition
from task_families.uart_spool_v1 import oracle
from task_families.uart_spool_v1.generate import TASKS,spec,HEADER,policy

START='ce769e3fdb519aec5e4fd613d501f01389a555091013358274c09ba4258053fe'
PARENT=Path('experiments/phase-ii/spool/spool-00-00.json')
NOTE='\nRepair the supplied queue implementation. Preserve all of the requirements above.\n'


def derive():
    from .study import replay
    raw=v.read(PARENT)
    base=next(composition())
    require(raw['slot']['condition']==base['condition'] and
            raw['initial']['spec.md']==spec(TASKS[0]),'Unknown parent')
    replay(raw)
    first=raw['trace'][2]['action']['content']
    check=raw['public']['public-04']
    require(fingerprint(first)==START==check['source_sha256'] and not policy(first)
            and check['reward']==0 and check['category']=='transition_mismatch','Missing failure')
    return first


def specs(first):
    base=next(composition())
    require(fingerprint(first)==START,'Unrelated queue')
    new_spec=spec(TASKS[0])+NOTE
    identity=dict(task=base['task'],spec=fingerprint(new_spec),initial=START,file='queue.sv',
                  parent=base['condition'],parent_trial='spool-00-00',parent_action=3)
    return [base,dict(identity,condition=v.api.digest(identity))]


def slots(first):
    records=specs(first)
    # Two matched blocks. Within each origin, reverse the feedback order on repetition.
    schedule=[(0,0),(1,1),(0,1),(1,0),(1,0),(0,1),(1,1),(0,0)]
    return [dict(task=records[r]['task'],condition=records[r]['condition'],trial=f'pin-{i:02d}',
                 repeat=i//4,arm='A',limits=asdict(v.arm(4,'A')),origin=('blank','repair')[r],
                 signal=bool(enhanced)) for i,(r,enhanced) in enumerate(schedule)]


def materials(first,origin):
    require(origin in ('blank','repair'),'Unknown starter')
    text=first if origin=='repair' else HEADER+'\n  // Complete the transmit queue.\nendmodule\n'
    return {'spec.md':spec(TASKS[0])+(NOTE if origin=='repair' else ''),'queue.sv':text}


def difference(raw,h):
    require(raw['evaluation_role']=='public' and raw['category']=='transition_mismatch' and
            raw['reward']==0 and raw['source_sha256']==h,'Not a matching public failure')
    d=raw['first_difference']
    key=d['check']
    require(key in ('valid','head','loss','serial','ready') and type(d['index']) is int and
            0<=d['index']<3944 and d['status']=='counterexample','Bad pin or cycle')
    for field in ('expected','actual'):
        pattern=r'[0-9a-fA-FxXzZ]{2}' if key=='head' else r'[01xXzZ]'
        require(isinstance(d[field],str) and re.fullmatch(pattern,d[field]),'Bad signal')
    require(d['expected']!=d['actual'],'Not a difference')
    return {k:d[k] for k in ('index','check','expected','actual')}


def attach(session,signal):
    require(session.task['task_id']==TASKS[0].key and session.filename=='queue.sv' and
            type(signal) is bool and not session.actions,'Unqualified observation')
    if not signal:
        return
    plain=session.handle
    def handle(action):
        obs=plain(action)
        if obs.get('status')=='FAIL' and obs['category']=='transition_mismatch':
            require(action['tool']=='test' and obs is session.trace[-1]['observation'],'Wrong event')
            obs['first_difference']=difference(session.last_grade,obs['source_sha256'])
            v.save(session.out/'trace.json',session.trace)
        return obs
    session.handle=handle


def execute(folder,task,files,grade,slot,exchange,clock=time.monotonic):
    limits=v.arm(4,'A')
    require(asdict(limits)==slot['limits'] and task.get('profile')=='finite','Unexpected profile')
    times=[]
    def timestamp():
        times.append(clock())
        return times[-1]
    s=v.start(folder,task,files,grade,limits)
    attach(s,slot['signal'])
    stop=v.solve(s,exchange,timestamp)
    v.save(folder/'stop.json',dict(reason=stop,submitted=s.submitted,actions=s.actions,
                                   tests=s.tests,clock=times))
    terminal=s.finalize(True)
    v.save(folder/'terminal.json',terminal)
    if s.submitted:
        src=s.out/'submission'/s.filename
        reserved=grade(src,folder/'reserved','heldout')
        require(reserved['source_sha256']==v.sha(src)==terminal['source_sha256'],'Unbound evaluation')
        v.save(folder/'reserved.json',reserved)
    return s


def audit(folder,task,files,grader,slot):
    replies=[]
    def send(i,body,timeout):
        q=v.read(folder/f'api-{i:02d}.json')
        require(q['request']==body,'Unbound observation')
        replies.append(q['response'])
        return q['response']
    def grade(path,dest,role):
        out=folder/'reserved' if role=='heldout' else folder/'session'/dest.name
        return grader.replay(out,role,v.sha(path))
    stopped=v.read(folder/'stop.json')
    times=iter(stopped['clock'])
    with TemporaryDirectory() as temp:
        tmp=Path(temp)
        session=execute(tmp,task,files,grade,slot,send,lambda:next(times))
        for f in tmp.rglob('*'):
            if f.is_file():
                require(v.sha(f)==v.sha(folder/f.relative_to(tmp)),'Replay drift')
        require(next(times,None) is None and len(replies)==len(list(folder.glob('api-*.json')))
                ==len({z['id'] for z in replies}),'Extra call or clock')
        for name in ('submission','terminal','../reserved','../reserved.json'):
            require((folder/'session'/name).exists()==session.submitted,'Grade without submission')
        require({f.name for f in session.out.glob('candidate-*')}==
                {f.name for f in (folder/'session').glob('candidate-*')} and
                len(list((folder/'session').glob('public-*')))==session.tests,'Extra candidate or grade')
        final=v.read(folder/'terminal.json')
        return dict(starts=1,requests=len(replies),actions=session.actions,tests=session.tests,
                    submitted=session.submitted,stop=stopped['reason'],source=final.get('source_sha256'),
                    reward=final['reward'],category=final['category'],tokens=sum(v.api.metering(q)[2] for q in replies),
                    server_models=sorted({q['model'] for q in replies}))


def probe(first,prefix):
    require(fingerprint(first)==START,'Unrelated source')
    expr="tx_valid = (count != 2'd0);"
    require(first.count(expr)==1,'Unexpected site')
    fixed=first.replace(expr,"tx_valid = !flush && (count != 2'd0);")
    for name,text in [('start',first),('masked',fixed),
                      ('discard',fixed.replace('data0 <= data1;', 'data0 <= data0;'))]:
        require(not policy(text),'Invalid source')
        for seed in (142,289,917):
            result=simulate(prefix,oracle.material(TASKS[0],seed),text)
            yield dict(name=name,source=fingerprint(text),seed=seed,**result)

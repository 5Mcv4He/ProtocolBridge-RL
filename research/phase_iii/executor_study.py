"""Compare an SDK tool executor with direct dispatch, retaining the same model loop."""
import argparse
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import json

from . import dispatcher, observe, preservation_policy as policy, preservation_study as study
from .exchange import v,require

ROOT = study.ROOT


def baseline():
    slots = {s['parent']:s for s in study.allocation() if s['arm']=='P'}
    for parent in policy.orders()['ranking']['coverage'][:12]:
        yield slots[parent]


def allocation():
    for i,slot in enumerate(baseline()):
        for j in range(2):
            executor = ('direct','sdk')[(i+j)%2]
            yield dict(slot,trial=f'execute-{i:02d}-{j}',executor=executor,paired_start=slot['trial'])


def checked(doc,meter):
    require(meter['executor']==doc['slot'].get('executor','sdk'),'Wrong tool arm')
    if meter['executor']=='direct':
        require(not meter['dispatches'] and not meter['setup'],'Unexpected external dispatch')
        return
    expected = []
    for e in doc['trace']:
        a = e['action']
        if not a:
            continue
        packet = dict(id=f'op{len(expected)+1}',name=a['tool'],
                      args={k:v for k,v in a.items() if k!='tool'})
        expected.append(dict(action=e['action_index'],packet=v.api.digest(packet),
                             observation=v.api.digest(e['observation'])))
    require(meter['setup']>0 and len(expected)==len(meter['dispatches']),'Dispatch count drift')
    for row,actual in zip(expected,meter['dispatches'],strict=True):
        require(actual['transport']>=0 and row.items()<=actual.items(),'Tool result drift')


def run(folder,task,files,grade,slot,send,python,clock=time.monotonic):
    require(slot['task']==task['task_id'] and slot['arm']=='P' and
            v.sha(files['spec.md'])==slot['spec'] and v.sha(files[task['deliverable']])==slot['initial'],
            'Unbound materials')
    s = v.start(folder,task,files,grade,v.Limits(**slot['limits']))
    observe.attach(s,slot)
    stamps = []
    def now():
        stamps.append(clock())
        return stamps[-1]
    records = []
    arm = slot.get('executor','sdk')
    require(arm in ('direct','sdk'),'Unknown adapter')
    with (dispatcher.worker(python) if arm=='sdk' else nullcontext()) as link:
        if link:
            dispatcher.attach(s,link,records)
        reason = v.solve(s,send,now)
    meter = dict(executor=arm,dispatches=records,setup=link[2] if link else 0)
    checked(dict(trace=s.trace,slot=slot),meter)
    v.save(folder/'meter.json',meter)
    v.save(folder/'stop.json',dict(reason=reason,clock=stamps,submitted=s.submitted,
                                   actions=s.actions,tests=s.tests))
    terminal = s.finalize(True)
    v.save(folder/'terminal.json',terminal)
    if s.submitted:
        f = s.out/'submission'/s.filename
        result = grade(f,folder/'reserved','heldout')
        require(v.sha(f)==terminal['source_sha256']==result['source_sha256'],'Unbound delivery')
        v.save(folder/'reserved.json',result)
    return meter


def replay(python,prefix):
    """Offline re-execution of archived model decisions. Never contact a provider."""
    for slot in baseline():
        doc = v.read(ROOT/'keep-study'/(slot['trial']+'.json'))
        require(doc['slot']==slot,'Wrong replay')
        study.observe(doc)
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            meta,files,g,review = policy.tasks.materialize(slot,work/'task',prefix)
            times = iter(doc['stop']['clock'])
            def send(i,body,timeout):
                rec = doc['calls'][i-1]
                require(rec['request']==v.api.digest(body),'Model history drift')
                return rec['response']
            root = work/'episode'
            root.mkdir()
            r = run(root,meta,files,g.grade,slot,send,python,lambda:next(times))
            require(v.read(root/'session/trace.json')==doc['trace'] and
                    v.read(root/'stop.json')==doc['stop'] and next(times,None) is None
                    and doc['terminal'].items()<=v.read(root/'terminal.json').items(),
                    'SDK changed outcome')
            yield dict(trial=slot['trial'],trace=v.api.digest(doc['trace']),meter=r,
                       source=doc['audit']['source'],reward=doc['audit']['reward'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python',type=Path,required=True)
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    for record in replay(args.python,args.prefix):
        print(json.dumps(record,sort_keys=True),flush=True)

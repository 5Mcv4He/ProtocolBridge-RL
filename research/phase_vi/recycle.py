"""Derive a new discrimination objective from a real optimization attempt."""
from argparse import ArgumentParser
from dataclasses import asdict
from pathlib import Path
import json

from research.phase_iii.exchange import replay
from .assets import pin,require,revisions
from .factory import Job, evaluate, interface, policy, qualify
from .cones import exhaustive
from .pipeline import write


def mine(doc,origin,out):
    trial=doc['slot']['trial']
    replay(doc)
    reference=doc['initial']['target.sv']
    require(origin['sha']==pin(reference),'Wrong ancestor')
    sig=interface(reference)
    require(sig and policy(reference),'Unsupported reference')
    truth=exhaustive(reference,sig)
    require(truth['status']=='resolved','Unresolved reference')
    expected=truth['words'].splitlines()
    rows=[]
    candidates=[]
    for kind,step,source,sha in revisions(doc):
        if kind!='edit':
            continue
        require(sha==pin(source),'Modified edit')
        result=evaluate(source) if interface(source)==sig else dict(status='interface')
        item=dict(step=step,sha=sha,status=result['status'])
        if item['status']=='mapped':
            errors=sum(p!=q for p,q in zip(expected,result['words'].splitlines(),strict=True))
            item.update(errors=errors,cells=result['cells'],depth=result['depth'])
            if 0<errors<len(expected):
                candidates.append((errors,step,source))
        rows.append(item)
    child=None
    for errors,step,source in sorted(candidates):
        parent=dict(stage='phase-vi',trial=trial,task=doc['task']['task_id'],step=step,
                    sha=pin(source),doc=doc['seal'])
        job=Job('witness',reference,source,{},[origin,parent])
        gate=qualify(job)
        child=job.name
        path=out/child
        write(path/'job',asdict(job))
        write(path/'gate',gate)
        break
    write(out/(pin(trial)+'.json'),dict(parent=trial,rows=rows,child=child,inputs=len(expected)))
    return child


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('trials',type=Path)
    cli.add_argument('controls',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--batch',default='design')
    args=cli.parse_args()
    controls={r['trial']:r for r in map(json.loads,args.controls.read_text().splitlines())}
    for doc in map(json.loads,args.trials.read_text().splitlines()):
        control=controls[doc['slot']['trial']]
        if control['batch']==args.batch and doc['task']['deliverable']=='target.sv':
            print(control['trial'],mine(doc,control['job']['parents'][0],args.out),flush=True)

"""Build sampled serial verification tasks and reproduce the open control matrix."""
from argparse import ArgumentParser
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv.audio_suite import v
from task_families.serial_observers import design, score
from task_families.serial_observers.verify import SerialGrade, ports
from .coverage import ROOT, read, digest, freeze, require
from .edges import verify

OPEN = ROOT/'observers-open.jsonl'
OPEN_PIN = '63b7e3d38aab9525f6bc28697e6274f7ef563834328dd0ac475500be408c7a0f'


def examples():
    for target in design.targets():
        g = SerialGrade(target)
        parent = digest(Path('tasks')/target.parent/'spec.md')
        keys = (*design.LEGAL,*(k for k,_,_ in target.errors),'compound','silent','constant')
        for stage in ('public','terminal','heldout'):
            mat = score.material(target,stage)
            for key in keys:
                src = target.source(key)
                require(not g.policy(src),'Control violates profile')
                yield dict(task=target.name,role=stage,control=key,spec=fingerprint(target.spec()),
                           parent=parent,source=fingerprint(src),verifier=v.api.digest(g.files),
                           bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),scheduled=mat[2]),mat,ports.strip_comments(src)


def simulate(prefix):
    for meta,mat,src in examples():
        outcome = challenge.simulate(prefix,mat,src)
        verify(meta,outcome)
        yield dict(meta,**outcome)


def audit(prefix=None,rerun=False):
    require(digest(OPEN)==OPEN_PIN,'Control manifest changed')
    for (meta,mat,src),result in zip(examples(),read(OPEN),strict=True):
        require(meta.items()<=result.items(),'Changed control')
        verify(meta,result)
        if rerun:
            require(observation(challenge.simulate(prefix,mat,src))==observation(result),'Control drift')


def catalog():
    audit()
    verifier = v.api.digest(SerialGrade.identity())
    for p in design.targets():
        for k in design.STARTS:
            src = p.source(k)
            meta = dict(task=p.name,kind=p.family,origin=k,spec=fingerprint(p.spec()),
                        initial=fingerprint(src),verifier=verifier)
            yield dict(meta,condition=v.api.digest(meta),bank=OPEN_PIN,feedback='category',
                       arm=k,limits=asdict(v.Limits(3,False,actions=16,requests=16))),p.spec(),src,p


def materialize(slot,root,prefix=None):
    for item,spec,src,p in catalog():
        if item=={k:z for k,z in slot.items() if k!='trial'}:
            root.mkdir(parents=True)
            files = {'spec.md':root/'spec.md','target.sv':root/'target.sv'}
            files['spec.md'].write_bytes(spec.encode())
            files['target.sv'].write_bytes(src.encode())
            return dict(task_id=p.name,deliverable='target.sv'),files,SerialGrade(p,prefix),SerialGrade.replay
    raise ValueError('Unknown serial verification contract')


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('list','controls','start','evaluate'))
    p.add_argument('--task')
    p.add_argument('--origin',choices=design.STARTS)
    for k in ('prefix','out','src'):
        p.add_argument('--'+k,type=Path)
    a = p.parse_args()
    if a.action=='controls':
        audit(a.prefix,True)
        print('Reproduced all observer controls')
        return
    slots = [s for s,_,_,_ in catalog() if a.task in (None,s['task']) and a.origin in (None,s['origin'])]
    if a.action=='list':
        for slot in slots:
            print(json.dumps(slot))
        return
    require(len(slots)==1 and a.out and not a.out.exists(),'Choose a unique input and a new destination')
    if a.action=='start':
        materialize(slots[0],a.out,a.prefix)
        return
    with TemporaryDirectory() as tmp:
        _,_,g,replay = materialize(slots[0],Path(tmp)/'start',a.prefix)
        sha = v.sha(a.src)
        r = g.grade(a.src,a.out,'terminal')
        require(replay(g,a.out,'terminal',sha)==r and v.sha(a.src)==sha,'Changed evaluation')
        print(json.dumps({k:r[k] for k in ('task_id','source_sha256','category','reward')}))


if __name__=='__main__':
    main()

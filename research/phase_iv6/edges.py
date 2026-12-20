"""Build and challenge the design and scoreboard variants of the four edge contracts."""
from dataclasses import asdict
from pathlib import Path
import json
import argparse
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_ii import challenge
from research.phase_iii.challenges import observation
from research.phase_iv.audio_suite import v
from task_families.edge_contracts import design, score
from task_families.edge_contracts.verify import EdgeGrade, ports
from .coverage import ROOT, read, digest, require


OPEN = ROOT/'edges-open.jsonl'
INDUSTRIAL = ROOT/'edges-vcs.jsonl'
STAGES = ('public','terminal','heldout')


def examples(terminal=False):
    for p in design.targets():
        grader = EdgeGrade(p)
        for stage in (('terminal',) if terminal else STAGES):
            mat = score.material(p,stage)
            meta = dict(task=p.name,role=stage,spec=fingerprint(p.spec()),
                        verifier=v.api.digest(grader.files),bench=fingerprint(mat[0]),
                        vectors=fingerprint(mat[1]),scheduled=mat[2])
            controls = {name:p.source(name) for name in design.LEGAL+design.STARTS[2:]}
            if p.observer:
                for name,value in [('silent',0),('constant',1)]:
                    controls[name] = p.source('design').replace('endmodule',f'assign bad={value};\nendmodule')
            for name,src in controls.items():
                require(not grader.policy(src),'Broken control')
                yield dict(meta,control=name,source=fingerprint(src)),mat,ports.strip_comments(src)


def verify(meta,result):
    if meta['control'] in design.LEGAL:
        require(observation(result)==dict(status='pass',observations=meta['scheduled']),
                'Reference failed or missing activity')
    else:
        require(result['status']=='counterexample' and result['expected']!=result['actual'] and
                0<=result['index']<meta['scheduled'] and set(result['actual'])<={'0','1'},
                'Missing functional evidence or uninitialized failure')


def simulate(prefix=None):
    for meta,mat,rtl in examples():
        result = challenge.simulate(prefix,mat,rtl)
        verify(meta,result)
        yield dict(meta,**result)

OPEN_PIN = '9bd7925ea989651adc2498997a93a32de4db22c9d309f273cf8f9135a18705af'
VCS_PIN = 'a6ac8dede6e926271f46a9d2c19f8599fb600d6de3d2ddeb00e47c29e70de741'


def audit(prefix=None,rerun=False):
    require(digest(OPEN)==OPEN_PIN and digest(INDUSTRIAL)==VCS_PIN,'Changed admission receipts')
    checked = {}
    for (meta,mat,rtl),result in zip(examples(),read(OPEN),strict=True):
        require(meta.items()<=result.items(),'Stale open result')
        verify(meta,result)
        if rerun:
            require(observation(challenge.simulate(prefix,mat,rtl))==observation(result),
                    'Open observation changed')
        if meta['role']=='terminal':
            checked[meta['task']+'-'+meta['control']] = (meta,mat,rtl,result)
    for row in read(INDUSTRIAL):
        require(row['title'] in checked,'Unregistered or repeated industrial check')
        meta,mat,rtl,result = checked.pop(row['title'])
        require(row['bench']==meta['bench'] and row['vectors']==meta['vectors']
                and row['source']==fingerprint(rtl) and observation(result)==row['observation']
                and row['compile_seconds']>0 and row['run_seconds']>0,
                'Inconsistent VCS result')
    require(not checked,'Industrial coverage missing')


def catalog():
    audit()
    verifier = v.api.digest(EdgeGrade.identity())
    for p in design.targets():
        spec = p.spec()
        for k in design.STARTS:
            start = p.source(k)
            meta = dict(task=p.name,kind=p.family,origin=k,spec=fingerprint(spec),
                        initial=fingerprint(start),verifier=verifier)
            yield dict(meta,condition=v.api.digest(meta),bank=v.api.digest([OPEN_PIN,VCS_PIN]),
                       feedback='category',arm=k,limits=asdict(v.Limits(3,False,actions=16,requests=16))),spec,start,p


def materialize(slot,root,prefix=None):
    for item,spec,src,p in catalog():
        if item=={k:z for k,z in slot.items() if k!='trial'}:
            root.mkdir(parents=True,exist_ok=False)
            files = {}
            for k,body in [('spec.md',spec),('target.sv',src)]:
                files[k] = root/k
                files[k].write_bytes(body.encode())
            return dict(task_id=p.name,deliverable='target.sv'),files,EdgeGrade(p,prefix),EdgeGrade.replay
    raise ValueError('Unapproved edge condition')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('list','start','evaluate','controls'))
    parser.add_argument('--task')
    parser.add_argument('--origin',choices=design.STARTS)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--src',type=Path)
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    if args.action=='controls':
        audit(args.prefix,True)
        print('Checked all open controls and industrial observation receipts')
        return
    slots = [s for s,_,_,_ in catalog() if args.task in (None,s['task'])
             and args.origin in (None,s['origin'])]
    if args.action=='list':
        for s in slots:
            print(json.dumps(s))
        return
    require(len(slots)==1 and args.out is not None,'Supply task, origin and output')
    if args.action=='start':
        materialize(slots[0],args.out,args.prefix)
        return
    require(args.src and args.src.is_file() and not args.out.exists(),'Need source and a fresh destination')
    with TemporaryDirectory() as tmp:
        _,_,g,replay = materialize(slots[0],Path(tmp)/'start',args.prefix)
        source = v.sha(args.src)
        args.out.mkdir(parents=True)
        result = g.grade(args.src,args.out/'terminal','terminal')
        require(replay(g,args.out/'terminal','terminal',source)==result and source==v.sha(args.src),
                'Regrade changed')
        print(json.dumps({k:result[k] for k in ('task_id','source_sha256','category','reward')}))


if __name__=='__main__':
    main()

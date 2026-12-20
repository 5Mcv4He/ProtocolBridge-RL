"""Independent UART design and observation conditions, sharing the edge contract."""
from dataclasses import asdict
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iv.audio_suite import v
from task_families.uart_frame import design, score, verify
from verification_components.rtl_interface_v1.ports import strip_comments
from research.phase_ii import challenge
from research.phase_iii.challenges import observation
from .coverage import ROOT, digest, read, require

OPEN = ROOT/'uart-open.jsonl'
VIP = ROOT/'uart-vip.jsonl'
ARMS = ('design','scaffold','timing','live','compound')


def controls(p):
    others = ('legacy',) if p.role=='tx' else ('blind','always_bad')
    return (*design.LEGAL,'timing','payload','live','accept','compound','design','scaffold',*others)


def grader(p):
    return verify.Tx if p.role=='tx' else verify.Monitor


def examples():
    for p in design.targets():
        for role in ('public','terminal','heldout'):
            mat = score.material(p,role)
            shared = dict(task=p.name,role=role,spec=fingerprint(p.spec()),
                          verifier=v.api.digest(grader(p).identity()),bench=fingerprint(mat[0]),
                          vectors=fingerprint(mat[1]),count=mat[2])
            for k in controls(p):
                src = design.source(p,k)
                require(not grader(p).policy(src),'Unsupported gate input')
                yield dict(shared,control=k,source=fingerprint(src)),mat,strip_comments(src)


def verify_industrial():
    from verifier.uart_tx import campaign_v5 as protocol
    require(digest(OPEN)=='e201065f6bfd184d17bbb057ca0b9f37e4ce87d85aafb3d457e9a7577d781a5d'
            and digest(VIP)=='814a16d23bae4a2d13cf387562f651133a7b40845d394687661fa79a70824a5f',
            'UART evidence changed')
    ref = {(x['task'],x['control']):x for x in read(OPEN) if x['role']=='terminal'}
    records = list(read(VIP))
    expected = {}
    for p in design.targets():
        for k in (*design.LEGAL,'accept',*(('legacy','live') if p.role=='tx' else ('blind','always_bad'))):
            expected[p.name+'-'+k] = (p,k)
    for r in records:
        tx = r['resource']=='UART VIP'
        name = r['task'].replace('uart_tx','frame_tx')+'-'+r['control'] if tx else r['title']
        require(name in expected and r['compile_exit']==0,'Missing qualified build')
        p,k = expected.pop(name)
        target = ref[p.name,k]
        require(tx==(p.role=='tx') and target['source']==r['source'],'Changed UART artifact')
        if tx:
            require(r['grader']==digest(Path(protocol.__file__)) and
                    r['verifier']==digest(Path(protocol.__file__).with_name('tb_v5.sv')) and
                    r['phase']=='terminal' and r['simulation_exit']==0 and
                    r['reward']==int(k in design.LEGAL) and
                    r['category']==('pass' if r['reward'] else 'transition_mismatch'),
                    'Unexpected VIP result')
            if r['reward']:
                require(r['cycle_checks']==256*16*p.length and r['frames']==r['accepted']==256
                        and r['stop_boundary']==256 and r['adjacent']==255 and
                        r['busy']==256*(28 if p.parity else 25),'Missing frame activity')
        else:
            require(r['resource']=='VCS' and not r['run_exit'] and r['bench']==target['bench']
                    and r['vectors']==target['vectors'] and r['observation']==observation(target),
                    'Monitor disagreement')
    require(not expected,'Missing industrial control')
    return len(records)


def audit(simulate=False,prefix=None):
    verify_industrial()
    counts = {}
    for r,(row,mat,src) in zip(read(OPEN),examples(),strict=True):
        require(row.items()<=r.items(),'Stale gate input')
        k = row['control']
        if k in design.LEGAL:
            require(observation(r)==dict(status='pass',observations=mat[2]),'Incomplete legal control')
        else:
            require(r['status']=='counterexample' and r['expected']!=r['actual'] and
                    0<=r['index']<mat[2],'No functional witness')
            if k not in ('design','scaffold'):
                require(set(r['actual'])<={'0','1'},'Unknown signal masks the injected defect')
        if simulate:
            require(observation(challenge.simulate(prefix,mat,src))==observation(r),'Recheck drift')
        counts[k] = counts.get(k,0)+1
    require(sum(counts.values())==126,'Incomplete UART probe')
    return counts


def catalog():
    audit()
    gate = digest(OPEN)
    for p in design.targets():
        spec = p.spec()
        for k in ARMS:
            src = design.source(p,k)
            meta = dict(task=p.name,kind='uart_'+p.role,origin=k,
                        spec=fingerprint(spec),initial=fingerprint(src),verifier=v.api.digest(grader(p).identity()))
            slot = dict(meta,condition=v.api.digest(meta),bank=gate,feedback='category',arm=k,
                        limits=asdict(v.Limits(3,False,actions=16,requests=16)))
            yield slot,spec,src,p


def materialize(slot,root,prefix=None):
    for item,spec,src,p in catalog():
        if item=={k:z for k,z in slot.items() if k!='trial'}:
            root.mkdir(parents=True,exist_ok=False)
            files = {}
            for k,body in [('spec.md',spec),('target.sv',src)]:
                files[k] = root/k
                files[k].write_bytes(body.encode())
            return dict(task_id=p.name,deliverable='target.sv'),files,grader(p)(p,prefix),grader(p).replay
    raise ValueError('Unapproved UART condition')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('list','start','evaluate','controls'))
    parser.add_argument('--task')
    parser.add_argument('--origin',choices=ARMS)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--src',type=Path)
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    if args.action=='controls':
        print(json.dumps(audit(True,args.prefix)))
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

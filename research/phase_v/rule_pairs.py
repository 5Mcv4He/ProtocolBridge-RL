"""Shared erroneous full modules under contrasting clocked contracts. Development only."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest,freeze,read,require
from . import cancellation as sim,catalog,consume,release,revision,semantics as sem,workbench


PIN = '7ecccc9540e5527b9b7f60436493e7069f415bc20773b179d40607b3a87e5db8'


def pairs():
    for name in sorted(catalog.CLOCKED):
        bank = workbench.BANKS[name]
        groups = defaultdict(list)
        for p in bank.engine.design.objects():
            groups[p.family,p.observer].append(p)
        for group in groups.values():
            for left,right in zip(group[::2],group[1::2],strict=True):
                require(left.header==right.header and left.inputs==right.inputs and
                        left.outputs==right.outputs and prompt(left)!=prompt(right),'Incompatible pair')
                yield bank,left,right


def prompt(p):
    # Remove template title (often includes rule name).
    return p.spec().split('\n',1)[1].lstrip()


def surfaces(bank,left,right):
    steps = bank.engine.Grade(left).steps
    seq = list(steps.drivers(left,'public') if bank.stem=='supervisors'
               else steps.drivers(left,*steps.STAGES['public']))
    seq = [tuple(map(int,b)) for b in seq]
    a,b = [[tuple(map(int,b)) for b in steps.predict(p,seq)] for p in (left,right)]
    require(seq[0][0] and a[0]==b[0] and a!=b,'No discriminating post-reset trace')
    if left.observer:
        # The same observed pins must be legal on both sides. Sample the left device.
        shape = SimpleNamespace(inputs=left.inputs+left.outputs,outputs=[(1,'bad')],observer=False)
        seq = [tuple(x)+tuple(y) for x,y in zip(seq,a,strict=True)]
        b = [(int(x!=y),) for x,y in zip(a,b,strict=True)]
        a = [(0,)]*len(seq)
    else:
        shape = left
    return tuple(sim.edge_audit.separate(sim.pack(shape,seq,want,1)) for want in (a,b))


def drafts(root,pin=release.CURRENT):
    sources = defaultdict(list)
    if root:
        for r in consume.rows(root,pin,phase='V',study_role='development'):
            if r['category']=='transition_mismatch' and r['current_reward']==0 and r['reward']==0:
                sources[r['task']].append(r)
    return sources


def input_text(parent):
    folder = release.DATA/'development'/parent['window']
    doc = consume.single(x for x in read(folder/'records.jsonl') if x['slot']['trial']==parent['trial'])
    text = doc['submission']
    require(fingerprint(text)==parent['source'] and doc['audit']['reward']==0,'Changed failed parent')
    return text


def choices(bank,left,right,sources):
    for p in (left,right):
        for r in sorted(sources[p.name],key=lambda x:x['trial'])[:2]:
            yield input_text(r),r['trial'],p.name
    yield left.source('compound'),None,left.name


def negative(bank,p,text,prefix,path):
    path.write_bytes(text.encode())
    result = bank.engine.Grade(p,prefix).evaluate(path,'terminal')
    obs = result.get('observation',{})
    return result['category']=='transition_mismatch' and set(obs['actual'])<={'0','1'}


def build(root,prefix):
    from tempfile import TemporaryDirectory
    sources = drafts(root)
    for bank,left,right in pairs():
        checks = []
        mats = surfaces(bank,left,right)
        for side,p in enumerate((left,right)):
            for kind in bank.engine.design.LEGAL:
                for j,m in enumerate(mats):
                    result = sim.run(bank,p,m,p.source(kind),prefix)
                    require((result['status']=='pass')==(j==side),'Rule controls do not separate')
                    if j!=side:
                        require(set(result['actual'])<={'0','1'} and result['index']>0,'Ambiguous control')
                        checks.append(result['index'])
        require(len(set(checks))==1,'Different first distinguishing edge')
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'target.sv'
            for text,parent,origin in choices(bank,left,right,sources):
                if all(negative(bank,p,text,prefix,path) for p in (left,right)):
                    break
            else:
                raise ValueError('No common faulty start for '+left.name)
        tasks = [p.name for p in (left,right)]
        specs = [fingerprint(prompt(p)) for p in (left,right)]
        initial = fingerprint(text)
        yield dict(bank=bank.stem,family=left.family,observer=left.observer,tasks=tasks,
                   initial=initial,specs=specs,origin=origin,parent=parent,
                   problems=[sem.key('paired-clock-v1',s,initial) for s in specs],
                   length=mats[0][2],first_difference=checks[0],
                   vectors=[fingerprint(m[1]) for m in mats],
                   verifier=sem.key(bank.engine.Grade(left).files))


def resolve(panel,key):
    require(digest(panel)==PIN,'Unapproved panel')
    row = consume.single(r for r in read(panel) if key in r['problems'])
    bank,left,right = consume.single((b,p,q) for b,p,q in pairs() if [p.name,q.name]==row['tasks'])
    p = (left,right)[row['problems'].index(key)]
    require(fingerprint(prompt(p))==row['specs'][row['problems'].index(key)] and
            sem.key(bank.engine.Grade(p).files)==row['verifier'],'Task drift')
    return row,bank,p,left,right


def operate(panel,key,out,root=None,src=None,prefix=None):
    row,bank,p,left,right = resolve(panel,key)
    if src is None:
        if row['parent']:
            require(root is not None,'Need a verified joint build')
            parent = consume.single(r for r in drafts(root)[row['origin']] if r['trial']==row['parent'])
            text = input_text(parent)
        else:
            text = left.source('compound')
        require(fingerprint(text)==row['initial'],'Wrong starter')
        out.mkdir(parents=True)
        (out/'spec.md').write_bytes(prompt(p).encode())
        (out/'target.sv').write_bytes(text.encode())
    else:
        freeze(out,[score(row,bank,p,left,right,src,prefix)])


def score(row,bank,p,left,right,src,prefix):
    key = row['problems'][row['tasks'].index(p.name)]
    grade = bank.engine.Grade(p,prefix)
    pin = digest(src)
    checks = []
    for stage in ('terminal','heldout'):
        r = grade.evaluate(src,stage)
        require(pin==r['source_sha256']==digest(src),'Candidate drift')
        checks.append(r['category'])
    v = revision.apply(dict(task=p.name),src,dict(r,source=pin),prefix)
    checks.append(v['category'])
    if all(x=='pass' for x in checks):
        # Opposing predictions on identical pins are part of this new acceptance gate.
        contrast = surfaces(bank,left,right)[row['tasks'].index(p.name)]
        require(fingerprint(contrast[1])==row['vectors'][row['tasks'].index(p.name)],
                'Contrast changed')
        checks.append(sim.run(bank,p,contrast,src.read_bytes().decode(),prefix)['status'])
    require(pin==digest(src),'Changed during review')
    reward = None if 'invalid_submission' in checks else int(all(s=='pass' for s in checks))
    return dict(problem=key,source=pin,reward=reward,checks=checks,panel=PIN)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('build','start','score'))
    cli.add_argument('out',type=Path)
    cli.add_argument('--root',type=Path)
    cli.add_argument('--src',type=Path)
    cli.add_argument('--problem')
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    if args.action=='build':
        require(args.root,'Supply a verified joint build')
        print(freeze(args.out,build(args.root,args.prefix)))
    else:
        require((args.src is not None)==(args.action=='score'),'Check supplied file')
        operate(release.DATA/'results/rule-pairs.jsonl',args.problem,args.out,args.root,args.src,args.prefix)

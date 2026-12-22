"""Cold reassessment of controls on both sides. Never count these as agent attempts."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze,require
from . import consume,release,rule_pairs as rp


def examples(root,prefix):
    panel = consume.authenticated(release.DATA/'results/rule-pairs.jsonl',rp.PIN)
    parents = rp.drafts(root)
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'target.sv'
        for (bank,left,right),row in zip(rp.pairs(),panel,strict=True):
            require([left.name,right.name]==row['tasks'],'Contract drift')
            if row['parent']:
                r = consume.single(x for x in parents[row['origin']] if x['trial']==row['parent'])
                draft = rp.input_text(r)
            else:
                draft = left.source('compound')
            require(rp.fingerprint(draft)==row['initial'],'Different draft')
            for p,q in ((left,right),(right,left)):
                for k in bank.engine.design.LEGAL:
                    path.write_bytes(p.source(k).encode())
                    for target in (p,q):
                        result = rp.score(row,bank,target,left,right,path,prefix)
                        require(result['reward']==int(target==p),'Wrong contractual boundary')
                        yield dict(result,implementation=k,owner=p.name)
                path.write_bytes(draft.encode())
                result = rp.score(row,bank,p,left,right,path,prefix)
                require(result['reward']==0,'No real functional error')
                yield dict(result,implementation='draft',owner=row['origin'])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    print(freeze(args.out,examples(args.root,args.prefix)))

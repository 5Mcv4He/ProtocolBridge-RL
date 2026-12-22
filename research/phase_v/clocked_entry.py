"""Export or score a common starter with the prospective boundary checks enabled."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import digest,freeze,require
from . import clocked_current as current,consume

DATA = current.review.DATA
PINS = {
    'transition':'95020542b183148c2de1810982d35b591869085ace0e3e1ecc8deca22baf7038',
    'challenge':'64ab75c94f4d7c15d70b1603c9d40c698dda106af4078809daf7c344af00e65b',
    'gate':'e3661e0bee2a60d2a6c343753d865fb3adaeba94d6e0c10ad70d93f46d4dad20',
}


def receipts(name):
    return consume.authenticated(DATA/(name+'.jsonl'),PINS[name])


def qualified():
    rows = list(receipts('transition'))
    require(rows==list(current.transitions()),'Different pairing or verifier')
    for name in ('challenge','gate'):
        receipts(name)
    return current.BANK


def resolve(problem):
    return consume.single(r for r in qualified().catalog() if r[0]['key']==problem)


def score(problem,src,prefix):
    item,slot,_ = resolve(problem)
    pin = digest(src)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        _,_,grade,replay = current.BANK.bind(slot,root/'initial',prefix)
        result = grade.grade(src,root/'terminal','terminal')
        require(result==replay(grade,root/'terminal','terminal',pin) and digest(src)==pin,
                'Candidate or result mismatch')
        return dict(problem=problem,config=item['config'],source=pin,verifier=slot['verifier'],
                    reward=result['reward'],category=result['category'],checks=result['review']['checks'])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('start','score'))
    cli.add_argument('out',type=Path)
    cli.add_argument('--problem',required=True)
    cli.add_argument('--prefix',required=True,type=Path)
    cli.add_argument('--src',type=Path)
    args = cli.parse_args()
    if args.action=='start':
        current.BANK.bind(resolve(args.problem)[1],args.out,args.prefix)
    elif args.src:
        print(freeze(args.out,[score(args.problem,args.src,args.prefix)]))
    else:
        cli.error('Provide --src')

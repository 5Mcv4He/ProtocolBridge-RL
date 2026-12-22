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


PINS5 = {
    'transition':'fa1b050baf74a059e7fe4f119b83f0fdddcdc43503e90155635375188a4875cc',
    'challenge':'605a1dbc716892dc2033bdefdc2aa4bf90ae96ee186e69698abfb9d68363ef85',
    'gate':'70b2779b0093075f4924903d248c1735caf4f15004913f1df5e3549a9106626b',
}


def qualified(*,channels=False):
    rows = list(receipts('transition'))
    require(rows==list(current.transitions()),'Different pairing or verifier')
    for name in ('challenge','gate'):
        receipts(name)
    if channels:
        from . import channel_pairs as fresh
        for name,pin in PINS5.items():
            evidence = consume.authenticated(fresh.review.DATA/(name+'.jsonl'),pin)
            if name=='transition':
                require(list(evidence)==list(fresh.transitions()),'Changed channel verifier or pairing')
        return fresh.BANK
    return current.BANK


def resolve(problem,*,channels=False):
    return consume.single(r for r in qualified(channels=channels).catalog() if r[0]['key']==problem)


def score(problem,src,prefix,*,channels=False):
    item,slot,_ = resolve(problem,channels=channels)
    pin = digest(src)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        _,_,grade,replay = qualified(channels=channels).bind(slot,root/'initial',prefix)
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
    cli.add_argument('--channels',action='store_true',help='Use channel-change-v5')
    args = cli.parse_args()
    if args.action=='start':
        qualified(channels=args.channels).bind(resolve(args.problem,channels=args.channels)[1],args.out,args.prefix)
    elif args.src:
        print(freeze(args.out,[score(args.problem,args.src,args.prefix,channels=args.channels)]))
    else:
        cli.error('Provide --src')

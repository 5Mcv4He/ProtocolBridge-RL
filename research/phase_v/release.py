"""Offline operator entry for the frozen, revised joint release."""
from argparse import ArgumentParser
import json
from pathlib import Path

from research.phase_iv6.coverage import digest,require
from . import consume,product,revision,reference,outcomes,field_evidence,suite

DATA = suite.ROOT
DEVELOPMENT = DATA/'development/atlas3277.jsonl'
FORMAL = DATA/'formal/formal.jsonl'
EXTRA = DATA/'supplement/extra-38.jsonl'
DEV_PIN = '6a5704a9483b891168ecae6c47b3f110695159f4fbbc328dd33d2cd7aefdfe39'
CURRENT = '5925271ef3df3ce0182c7372529c868129df6aedf25d0336662c18894d567eb9'
REPORT = '59ca00501a98252e43e73c4271f73825b2f390f3aad448744714729f8a38f05f'


def summary():
    value = consume.single(consume.authenticated(DATA/'current3277.jsonl',CURRENT))
    require(value['scope']['development']==DEV_PIN and value['scope']['formal']==reference.INDEX
            and value['scope']['extra']==field_evidence.PANEL,'Release version mismatch')
    return value


def rebuild(prior,edits,prefix,root):
    raw = root/'raw'
    now = root/'revised'
    before = summary()['previous']
    require(not root.exists(),'Use a new destination')
    pin = product.build(prior,edits,DEVELOPMENT.parent,DEVELOPMENT,DEV_PIN,raw,
                        FORMAL,reference.INDEX,EXTRA,field_evidence.PANEL)
    require(pin==before,'Raw product drift')
    require(revision.build(raw,pin,prefix,now,True)==CURRENT,'Review drift')
    require(outcomes.build(now,CURRENT,root/'results')==REPORT,'Report drift')
    return summary()['current']


def trace(root,trial):
    return consume.trace(root/'revised',CURRENT,trial,DEVELOPMENT,FORMAL,EXTRA)


def audit(folder):
    report = consume.single(consume.authenticated(folder/'summary.jsonl',REPORT))
    require(report['root']==CURRENT,'Unrelated report')
    for name in ('obligations','confirmations'):
        require(digest(folder/(name+'.jsonl'))==report[name],'Changed '+name)
    return report


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest='action',required=True)
    build = cli.add_parser('build')
    for key in ('prior','edits','root'):
        build.add_argument(key,type=Path)
    build.add_argument('--prefix',type=Path,required=True)
    get = cli.add_parser('trace')
    get.add_argument('root',type=Path)
    get.add_argument('trial')
    show = cli.add_parser('summary')
    show.add_argument('--axis')
    args = parser.parse_args()
    if args.action=='build':
        result = rebuild(args.prior,args.edits,args.prefix,args.root)
    elif args.action=='trace':
        result = trace(args.root,args.trial)
    else:
        stats = audit(DATA/'results')
        result = stats['axes'][args.axis] if args.axis else dict(revised=stats['overall'],
                original=summary()['added'],changes=stats['moves'],resources=summary()['resources'])
    print(json.dumps(result,ensure_ascii=False,indent=2))

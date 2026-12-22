"""Quarantined control samples and alternative-answer collision review for response tests."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze, require
from . import adaptive_data, consume, exposure, semantics as sem, stream_product
from .policy_audit import messages
from .response_entry import DATA, BANK, gate
from .cancel_entry import BANK as CANCEL
from . import cancel_gate

RELEASE = 'aa71e40ca01fdbaff8d267b06fe0264b128d2836fe178c53c670cb199a79e347'
TEMPLATE = 'response-probe-v1'
CANCELLATION = 'burst-cancellation-v1'


def examples(codec, prefix):
    encode = sem.chatml(codec)
    rows = []
    with TemporaryDirectory() as folder:
        path = Path(folder)/BANK.filename
        for bank,item,slot,p in batches():
            cancel = bank is CANCEL
            source = cancel_gate.model.DEVICE.family if cancel else p.base
            template = CANCELLATION if cancel else TEMPLATE
            parents = [sem.identity(device.spec(),'target.sv',device.source(origin),source,'slots',
                       device.name,'implementation')['problem'] for device in gate.design.devices(source)
                       for origin in gate.design.design.STARTS]
            if cancel:
                parents.extend(cancel_gate.model.TRIALS)
            start = p.source(slot['origin'])
            meta = sem.identity(p.spec(), BANK.filename, start, source, template, p.name,
                                item['activity'], parents)
            answers = solutions(p,cancel)
            chat = messages(p.spec(), BANK.filename, start, gate.design.encode(answers[0]))
            path.write_text(chat[-1]['content'])
            grade = bank.engine.Grade(p,prefix).evaluate(path,'terminal')
            require(grade['reward']==1, 'Rejected engineering control')
            row = sem.identify(meta,chat,encode)
            rows.append(dict(row,artifact=grade['source_sha256'],task=p.name,start=slot['origin'],
                             verifier=slot['verifier'],config=item['config'],joint=template,
                             behavior=sem.key(source,sorted(answers)),kind='engineering_control',
                             partition='diagnostic',messages=chat))
    sem.isolate(rows, strict=True)
    return rows


def batches():
    for bank in (BANK,CANCEL):
        for entry in bank.catalog():
            yield (bank,*entry)


def solutions(p,cancel):
    return (cancel_gate.design if cancel else gate.search).solutions(p)


def alternatives(r):
    if r['template'] in (TEMPLATE,CANCELLATION):
        cancel = r['template']==CANCELLATION
        jobs = (cancel_gate.design if cancel else gate.design).objects()
        p = consume.single(p for p in jobs if p.name==r['task'])
        for word in solutions(p,cancel)[1:]:
            yield messages(p.spec(),BANK.filename,p.source(r['start']),gate.design.encode(word))


def review(rows,args):
    prior = adaptive_data.examples(args.codec,args.prefix)
    adaptive_data.authorize(prior)
    checks, summary = exposure.review(args.root,args.ids,args.codec,args.edges,args.prefix,
                                     additional=prior+rows,alternatives=alternatives)
    original, before = exposure.published()
    require(summary['problems']==len(before)+len(prior)+len(rows), 'Missing exposures')
    extra = [r for r in checks if r['template'] in (TEMPLATE,CANCELLATION)]
    require(len(extra)==len(rows) and set(summary['partition']['remaining'])<=
            set(original['partition']['remaining']), 'Lost protection')
    args.out.mkdir()
    pin = freeze(args.out/'exposures.jsonl',extra)
    print(freeze(args.out/'preflight.jsonl',[dict(summary,exposures=pin,
          previous=adaptive_data.RELEASE,increment=stream_product.stats(rows))]))


def authorize(rows):
    doc = consume.single(consume.authenticated(DATA/'preflight.jsonl',RELEASE))
    require(doc['previous']==adaptive_data.RELEASE and doc['tokenizer']==sem.VOCAB
            and doc['template']==sem.TEMPLATE and doc['increment']==stream_product.stats(rows),
            'Changed sample identity')
    checked = list(consume.authenticated(DATA/'exposures.jsonl',doc['exposures']))
    require(len(rows)==len(checked) and exposure.approved(rows)==
            {x['problem']:x['approved'] for x in checked}, 'Unreviewed samples')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path,required=True)
    cli.add_argument('codec',type=Path)
    sub = cli.add_subparsers(dest='command',required=True)
    audit = sub.add_parser('review')
    for field in ('root','ids','edges','out'):
        audit.add_argument(field,type=Path)
    sub.add_parser('export').add_argument('out',type=Path)
    args = cli.parse_args()
    rows = examples(args.codec,args.prefix)
    if args.command=='review':
        review(rows,args)
    else:
        authorize(rows)
        print(freeze(args.out,rows))

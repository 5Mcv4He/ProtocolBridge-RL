"""Check the full optimal answer sets, never export these controls as training demonstrations."""
from argparse import ArgumentParser
from pathlib import Path
import json
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze, require
from . import adaptive_data, consume, exposure, semantics as sem, stream_product, response_data
from .policy_audit import messages
from .stereo_entry import DATA, BANK, gate

TEMPLATE = 'stereo-isolation-v1'
RELEASE = '3d1f369e171c74babb82334249cabbfa0320f604dc7d27000d504b285fb4f8f9'


def examples(codec,prefix):
    encode = sem.chatml(codec)
    design = gate.design
    source = design.design.AUDIO
    parents = [sem.identity(d.spec(),'target.sv',d.source(origin),source,'media',d.name,
               'implementation')['problem'] for d in design.DEVICES for origin in design.design.STARTS]
    parents.append('vstd-2-v-ff74e5f6e48cf7')
    rows = []
    with TemporaryDirectory() as folder:
        path = Path(folder)/BANK.filename
        for item,slot,p in BANK.catalog():
            start = p.source(slot['origin'])
            meta = sem.identity(p.spec(),BANK.filename,start,source,TEMPLATE,p.name,item['activity'],parents)
            answers = design.solutions(p)
            chat = messages(p.spec(),BANK.filename,start,design.encode(answers[0]))
            path.write_text(chat[-1]['content'])
            grade = gate.Grade(p,prefix).evaluate(path,'terminal')
            require(grade['reward']==1,'Rejected control')
            rows.append(dict(sem.identify(meta,chat,encode),artifact=grade['source_sha256'],
                             task=p.name,start=slot['origin'],verifier=slot['verifier'],config=item['config'],
                             joint=TEMPLATE,behavior=sem.key(source,sorted(answers)),kind='engineering_control',
                             partition='diagnostic',messages=chat))
    sem.isolate(rows,strict=True)
    return rows


FAULTS = 'archive-faults-v1'
SEARCH = 'boundary-search-v1'
FAULT_RELEASE = '787cd23f2374ab2baa65c3ca407bf9318d181c2e1505190332c9995b125e06c9'


def fault_examples(codec,prefix):
    from . import channel_repairs as repairs, search_entry
    encode = sem.chatml(codec)
    rows = []
    source = gate.design.design.AUDIO
    def add(meta,chat,pin,behavior,**fields):
        rows.append(dict(sem.identify(meta,chat,encode),artifact=pin,behavior=behavior,
                         joint=source,kind='engineering_control',partition='diagnostic',
                         messages=chat,**fields))

    with TemporaryDirectory() as td:
        path = Path(td)/'stimulus.json'
        for item,slot,p in search_entry.BANK.catalog():
            start = p.source(slot['origin'])
            answer, = p.solutions()
            chat = messages(p.spec(),path.name,start,json.dumps(answer))
            path.write_text(chat[-1]['content'])
            grade = search_entry.gate.Grade(p,prefix).evaluate(path,'terminal')
            require(grade['reward']==1,'Invalid search control')
            meta = sem.identity(p.spec(),path.name,start,source,SEARCH,p.name,item['activity'],item['parents'])
            add(meta,chat,grade['source_sha256'],sem.key(SEARCH,answer),task=p.name,
                start=slot['origin'],verifier=slot['verifier'],config=item['config'])

        path = Path(td)/'target.sv'
        for job in repairs.tasks():
            meta,_,d,src = job
            t = meta['trial']
            chat = messages(d.spec(),path.name,src,repairs.edit(t,src))
            path.write_text(chat[-1]['content'])
            result = repairs.score(job,path,prefix)
            require(result['reward']==1 and meta['problem']==result['problem'],'Invalid local repair')
            # Same output contract is a conservative grouping proxy, not functional equivalence.
            add(meta,chat,result['source'],sem.key(FAULTS,d.name),start='archived',
                config=sem.key(FAULTS,meta['problem'],t,meta['template']),
                verifier=repairs.review.gate.VERSION,behavior_scope='contract_proxy')
    sem.isolate(rows,strict=True)
    return rows


def alternatives(r):
    if r['template'] in (SEARCH,'channel-change-v5'):
        return
    if r['template']!=TEMPLATE:
        yield from response_data.alternatives(r)
        return
    d = gate.design
    job = consume.single(p for p in d.objects() if p.name==r['task'])
    for word in d.solutions(job)[1:]:
        yield messages(job.spec(),BANK.filename,job.source(r['start']),d.encode(word))


def review(rows,args):
    fault = args.faults
    prior = []
    for module in (adaptive_data,response_data):
        batch = module.examples(args.codec,args.prefix)
        module.authorize(batch)
        prior.extend(batch)
    if fault:
        batch = examples(args.codec,args.prefix)
        authorize(batch)
        prior.extend(batch)
    checks, summary = exposure.review(args.root,args.ids,args.codec,args.edges,args.prefix,
                                     additional=prior+rows,alternatives=alternatives)
    original, before = exposure.published()
    require(summary['problems']==len(before)+len(prior)+len(rows),'Missing exposures')
    extra = [r for r in checks if r['problem'] in {x['problem'] for x in rows}]
    require(len(extra)==len(rows) and set(summary['partition']['remaining'])<=
            set(original['partition']['remaining']),'Lost protection')
    args.out.mkdir()
    stem = 'fault-' if fault else ''
    pin = freeze(args.out/(stem+'exposures.jsonl'),extra)
    print(freeze(args.out/(stem+'preflight.jsonl'),[dict(summary,exposures=pin,
          previous=RELEASE if fault else response_data.RELEASE,increment=stream_product.stats(rows))]))


def authorize(rows,fault=False):
    stem = "fault-" if fault else ""
    doc = consume.single(consume.authenticated(DATA/(stem+'preflight.jsonl'),FAULT_RELEASE if fault else RELEASE))
    require(doc['previous']==(RELEASE if fault else response_data.RELEASE) and doc['tokenizer']==sem.VOCAB
            and doc['template']==sem.TEMPLATE and doc['increment']==stream_product.stats(rows),
            'Changed control identity')
    checked = list(consume.authenticated(DATA/(stem+'exposures.jsonl'),doc['exposures']))
    require(len(rows)==len(checked) and exposure.approved(rows)==
            {x['problem']:x['approved'] for x in checked},'Unreviewed samples')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path,required=True)
    cli.add_argument('--faults',action='store_true')
    cli.add_argument('codec',type=Path)
    sub = cli.add_subparsers(dest='command',required=True)
    audit = sub.add_parser('review')
    for field in ('root','ids','edges','out'):
        audit.add_argument(field,type=Path)
    sub.add_parser('export').add_argument('out',type=Path)
    args = cli.parse_args()
    rows = (fault_examples if args.faults else examples)(args.codec,args.prefix)
    if args.command=='review':
        review(rows,args)
    else:
        authorize(rows,args.faults)
        print(freeze(args.out,rows))

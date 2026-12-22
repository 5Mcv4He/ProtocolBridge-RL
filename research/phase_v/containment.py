"""Check label reuse inside prompts, distinct from equality of whole inputs or labels."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
from itertools import chain

from research.phase_iv6.coverage import freeze,require
from . import consume,counterfactual as cf,diversity,policy_audit,release,rule_pairs as rp,semantics as sem

PIN = '615565bdc93c3a86f780122d30296f0245b367e40f13b5da42a45354857ef383'


def metadata(snapshot):
    if snapshot is None:
        return consume.single(consume.authenticated(release.DATA/'results/diversity.jsonl',PIN))
    from .snapshots import BOUNDARIES,CLOCKED,CONTRAST,MONITOR,PAIRED
    if snapshot==BOUNDARIES:
        return consume.single(consume.authenticated(snapshot.directory/'diversity.jsonl',
            '00e8301a725f9827074029a7aee9fe1912677b71ff6dd1d9b656ce2b4d5da3fc'))
    if snapshot==CLOCKED:
        return consume.single(consume.authenticated(snapshot.directory/'diversity.jsonl',
            'b400a4f2951aa57c20250f4ad45d1398e13a903033d533e77a5e22c78c7d3830'))
    if snapshot==CONTRAST:
        return consume.single(consume.authenticated(snapshot.directory/'diversity.jsonl',
            '7d8f4f302b9420b41a623cae86be7e1c2c8b5d9087b559af4252abe0ee3570ce'))
    if snapshot==MONITOR:
        return consume.single(consume.authenticated(snapshot.directory/'diversity.jsonl',
            '2d3cf5949fd5d64854d980c54a3a8e19a1a3011660d3afd85bb391c2987c2889'))
    require(snapshot==PAIRED,'Unknown cohort')
    return consume.single(consume.authenticated(snapshot.directory/'diversity.jsonl',
        '276848bf734d9b317e74199502b714ca02c0699c0d81db2d8634d21f8a32a30e'))


def samples(root,snapshot=None):
    base = snapshot.validate()[0] if snapshot else release.summary()
    manifest = snapshot.development if snapshot else release.DEVELOPMENT
    meta = metadata(snapshot)
    require(meta['root']==(snapshot.current if snapshot else release.CURRENT) and meta['tokenizer']==sem.VOCAB and
            meta['template']==sem.TEMPLATE,'Incompatible format')
    scope = dict(base['scope'],manifest=manifest.name,
                 formal_index=release.FORMAL.relative_to(release.DATA),
                 extra_index=release.EXTRA.relative_to(release.DATA))
    for _,d in diversity.documents(release.DATA,scope):
        t = d['slot']['trial']
        start = d['initial']
        file, = start.keys()-{'spec.md'}
        yield t,policy_audit.messages(start['spec.md'],file,start[file],d.get('submission',''))
    for p,arm,m in cf.enrollment():
        yield m['problem'],cf.public(p,arm)+[dict(role='assistant',content=p.source('good').strip())]
    parents = rp.drafts(root,meta['root'])
    rows = consume.authenticated(release.DATA/'results/rule-pairs.jsonl',rp.PIN)
    for (bank,left,right),r in zip(rp.pairs(),rows,strict=True):
        if r['parent']:
            doc = consume.single(x for x in parents[r['origin']] if x['trial']==r['parent'])
            draft = rp.input_text(doc)
        else:
            draft = left.source('compound')
        require(rp.fingerprint(draft)==r['initial'] and r['tasks']==[left.name,right.name],'Wrong pair')
        for key,p in zip(r['problems'],(left,right),strict=True):
            ref = p.source(bank.engine.design.LEGAL[0])
            yield key,policy_audit.messages(rp.prompt(p),'target.sv',draft,ref)


def fields(chat,encode):
    prompt = encode(chat[:2])
    full = encode(chat)
    label = full[len(prompt):]
    end = encode(chat[:2]+[dict(role='assistant',content='')])[len(prompt):]
    require(end and label[-len(end):]==end and full[:len(prompt)]==prompt,
            'Unstable assistant boundary')
    return tuple(prompt),tuple(label[:-len(end)]),sem.key(label)


def matches(needles,prompts,width=6):
    """Exact contiguous token matches including overlaps. Preserve short labels separately."""
    require(width>0,'Invalid prefix width')
    index = defaultdict(list)
    for key,pattern in needles.items():
        if pattern:
            index[tuple(pattern[:width])].append((key,tuple(pattern)))
    lengths = sorted({len(pin) for pin in index})
    for pid,sequence in prompts.items():
        tokens = tuple(sequence)
        hits = set()
        for n in lengths:
            for i in range(len(tokens)-n+1):
                for key,pattern in index.get(tokens[i:i+n],()):
                    if key not in hits and tokens[i:i+len(pattern)]==pattern:
                        hits.add(key)
                        yield key,pid


def graph(root,ids,encode,extra=(),snapshot=None):
    report = metadata(snapshot)
    known = {r['trial']:r for r in consume.authenticated(ids,report['identities'])}
    prompts,labels = {},{}
    owners,readers = defaultdict(list),defaultdict(list)
    texts,answers = {},{}
    tags = {}
    for trial,chat in chain(samples(root,snapshot),extra):
        require(trial not in tags,'Repeated sample')
        old = known.pop(trial,None)
        pid,answer,key = fields(chat,encode)
        prompt = sem.key(pid)
        if old:
            require(old['prompt']==prompt and ('label' not in old or old['label']==key),'Token drift')
            tags[trial] = old['study_role'] if old['study_role'] in ('standard','diagnostic') else (
                'outside' if old['eligibility'] and not old['panel_collision'] else 'other')
        else:
            tags[trial] = 'diagnostic'
        readers[prompt].append(trial)
        prompts[prompt] = pid
        texts[prompt] = sem.normal(chat[1]['content'])
        if answer:
            owners[key].append(trial)
            labels[key] = answer
            answers[key] = sem.normal(chat[2]['content'])
    require(not known,'Missing historical inputs')
    links = defaultdict(set)
    for k,pid in matches(labels,prompts):
        links[k,pid].add('tokens')
    for k,label in answers.items():
        if label:
            for pid,text in texts.items():
                if label in text:
                    links[k,pid].add('text')
    for (k,pid),methods in sorted(links.items()):
        yield dict(label=k,prompt=pid,length=len(labels[k]),matches=sorted(methods),
                   owners={t:tags[t] for t in owners[k]},readers={t:tags[t] for t in readers[pid]})


def closure(records,edges,held):
    """A collision with a non-candidate can still bridge to another evaluation group."""
    nodes = [dict(trial=x['trial'],joint=x['joint'],cluster=x['collision_group'],
                  contact='single/'+x['trial']) for x in records]
    for pos,edge in enumerate(edges):
        for trial in set(edge['owners'])|set(edge['readers']):
            nodes.append(dict(trial=trial,joint='contact/'+trial,cluster='contact/'+trial,
                              contact='link/'+str(pos)))
    candidates = {x['trial'] for x in records if x['eligibility'] and not x['panel_collision']}
    blocked = set()
    groups = sem.groups(nodes,('trial','joint','cluster','contact'))
    for group in groups:
        names = {x['trial'] for x in group}
        if names & held:
            blocked |= names & candidates
    return dict(before=len(candidates),after=len(candidates-blocked),blocked=sorted(blocked),
                remaining=sorted(candidates-blocked))


def partition(root,ids,edges,ancestors=(),snapshot=None):
    edges = list(edges)  # Reuse the same evidence for protection and both closures.
    report = metadata(snapshot)
    rows = list(consume.authenticated(ids,report['identities']))
    protected = {x['trial'] for x in consume.rows(root,report['root'],phase='V')
                 if x['eligibility']['shares_reserved_group'] or x['eligibility']['shares_benchmark']
                 or x['study_role'] in ('standard','diagnostic')}
    for edge in edges:
        for field in ('owners','readers'):
            protected.update(t for t,role in edge[field].items() if role=='diagnostic')
    # Include ancestors of diagnostic clocked starts even if tokenization masks the match.
    parents = {x['parent'] for x in consume.authenticated(release.DATA/'results/rule-pairs.jsonl',rp.PIN)
               if x['parent']}
    parents.update(ancestors)
    return dict(whole=closure(rows,edges,protected|parents),
                sensitivity_ge8=closure(rows,[x for x in edges if x['length']>=8],protected|parents))


def summarize(rows,pin=release.CURRENT):
    counts = defaultdict(set)
    block = set()
    for r in rows:
        for a,av in r['owners'].items():
            for b,bv in r['readers'].items():
                bucket = 'short' if r['length']<8 else 'long'
                key = 'self' if a==b else f'{av} -> {bv}'
                counts[bucket,key].add((r['label'],r['prompt']))
                if av=='outside' and bv in ('standard','diagnostic'):
                    block.add(a)
                if bv=='outside' and av in ('standard','diagnostic'):
                    block.add(b)
    return dict(root=pin,links=len(rows),
                methods=Counter('+'.join(r['matches']) for r in rows),
                by_direction=[dict(length=k,relation=d,edges=len(s)) for (k,d),s in sorted(counts.items())],
                further_exclusions=sorted(block))


def supplement(root,current,*,review,monitor,contrast,clocked,escape,boundaries):
    """Rebuild the selected diagnostic messages and protected ancestors without a CLI."""
    require(not boundaries or (clocked and escape and review),'Incomplete boundary panel')
    extra,parents = [],set()
    if review:
        from .change_review import cases
        for meta,spec,start,(base,bank,d,p,q) in cases(root,current):
            # Use the starting text as a reference only when it already passes.
            ref = start if meta['starter_reward'] else d.source(bank.engine.design.LEGAL[1])
            extra.append((meta['problem'],policy_audit.messages(spec,meta['file'],start,ref)))
            parents.update(meta['parents'])
        require(len(extra)==12 and len(parents)==6,'Incomplete additional panel')
    if monitor or contrast or clocked:
        from . import alarm_tasks
        for key,(row,task,start) in alarm_tasks.panel().items():
            ref = task.reference(task.bank.engine.design.LEGAL[0],task.level)
            extra.append((key,policy_audit.messages(task.spec(),'target.sv',start,ref)))
            parents.update(row['parents'])
    if contrast or clocked:
        from .contrast_entry import design,identity
        from .contrast_fixed import FULL
        from .contrast_order import LAST
        for job in design.objects():
            answer = design.compact(design.example(job))
            extra.append((identity(job)['problem'],policy_audit.messages(job.spec(),'stimulus.json',job.source(),answer)))
        from .contrast_shortcuts import variants
        for meta,job in variants():
            if meta['relation']!='original':
                answer = design.compact(design.answer(job,job.given))
                extra.append((meta['problem'],policy_audit.messages(job.spec(),'stimulus.json',job.source(),answer)))
        for bank in (FULL,LAST):
            for item,slot,job in bank.catalog():
                target = design.example(job.parent)
                del target['rows']
                extra.append((item['key'],policy_audit.messages(job.spec(),'stimulus.json',job.source(),design.compact(target))))
    if escape:
        from . import escape_gate
        for job in escape_gate.design.objects():
            meta = escape_gate.identity(job)
            answer = escape_gate.design.compact(job.answer())
            extra.append((meta['problem'],policy_audit.messages(job.spec(),meta['file'],job.source(),answer)))
            parents.update(meta['parents'])
    if boundaries:
        from . import escape_compact,pin_report
        for job in escape_gate.design.objects():
            meta,chat = escape_compact.sample(job)
            extra.append((meta['problem'],chat))
            parents.update(meta['parents'])
        for meta,bank,d,spec,src in pin_report.tasks():
            target = pin_report.gate.fix(d.name,src,meta['trial'])
            extra.append((meta['problem'],policy_audit.messages(spec,meta['file'],src,target)))
            parents.update(meta['parents'])
    return extra,parents


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for name in ('root','identities','tokenizer','out'):
        cli.add_argument(name,type=Path)
    cli.add_argument('--review',action='store_true',help='Include retain-or-change-v1')
    cohort = cli.add_mutually_exclusive_group()
    cohort.add_argument('--clocked',action='store_true',help='Include the clocked pilot')
    cohort.add_argument('--contrast',action='store_true',help='Include comparative verification and fixed rows')
    cohort.add_argument('--monitor',action='store_true',help='Include the follow-up and its diagnostic panel')
    cohort.add_argument('--paired',action='store_true',help='Include the three measured policy waves')
    cohort.add_argument('--boundaries',action='store_true',help='Protect all probes and six boundary repairs')
    cli.add_argument('--escape',action='store_true',help='Also protect checker escape probes and parents')
    args = cli.parse_args()
    if args.boundaries:
        args.clocked = args.escape = args.review = True
    if args.escape and not (args.clocked and args.review):
        cli.error('Use --escape with --clocked --review')
    from .snapshots import BOUNDARIES,CLOCKED,CONTRAST,MONITOR,PAIRED
    version = CLOCKED if args.clocked else CONTRAST if args.contrast else MONITOR if args.monitor else PAIRED if args.paired else None
    if args.boundaries:
        version = BOUNDARIES
    current = version.current if version else release.CURRENT
    extra,parents = supplement(args.root,current,review=args.review,monitor=args.monitor,
                               contrast=args.contrast,clocked=args.clocked,escape=args.escape,
                               boundaries=args.boundaries)
    data = list(graph(args.root,args.identities,sem.chatml(args.tokenizer),extra,version))
    args.out.mkdir(parents=True)
    pin = freeze(args.out/'edges.jsonl',data)
    print(freeze(args.out/'summary.jsonl',[dict(summarize(data,current),edges=pin,partition=partition(args.root,args.identities,data,parents,version))]))

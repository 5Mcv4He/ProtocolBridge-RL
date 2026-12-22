"""Compare blind programs and paired retests under complete answer-set enumeration."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze,require,read,digest
from . import semantics as s,stream_pairs,stream_product
from .production_entry import PROGRAM,RETEST,DATA,programs,retest
from .policy_audit import messages


def accepted(job):
    if isinstance(job,retest.design.Log):
        return retest.labels(job)
    return {programs.design.encode(word) for word in programs.answers(job)}


def roster():
    for bank in (PROGRAM,RETEST):
        for item,slot,p in bank.catalog():
            k = slot['origin']
            meta = s.identity(p.spec(),item['file'],p.source(k),p.family,
                              'production-test-v1',p.name,item['activity'])
            yield dict(meta,start=k,task=p.name,joint='production-test-v1',
                       config=item['config'],suffix='.json',verifier=slot['verifier'],
                       behavior=s.key(sorted(accepted(p)))),p,slot,bank


def examples(encode,prefix):
    rows = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'answer.json'
        for meta,p,_,bank in roster():
            target = min(accepted(p))
            chat = messages(p.spec(),meta['file'],p.source(meta['start']),target)
            path.write_bytes(chat[-1]['content'].encode())
            r = bank.engine.Grade(p,prefix).evaluate(path,'terminal')
            require(r['reward']==1,'Unverified answer')
            row = s.identify(meta,chat,encode)
            rows.append(dict(row,kind='engineering_control',partition='diagnostic',
                             artifact=r['source_sha256'],messages=chat))
    s.isolate(rows,strict=True)
    return rows


def most_common(sets):
    counts = Counter(label for labels in sets for label in labels)
    return min(counts,key=lambda x:(-counts[x],x))


def ceiling(labels,choices):
    # Within one interface legal syntax is identical. Until a pass, a legal
    # guess gives the same failure category on every remaining contract.
    masks = {}
    for i,allowed in enumerate(labels):
        for word in allowed:
            masks[word] = masks.get(word,0)|(1<<i)
    states = {0}
    for _ in range(choices):
        states = {m|extra for extra in set(masks.values()) for m in states}
    return max(mask.bit_count() for mask in states)


def blind(jobs):
    # The oracle sees answer frequencies but can use only one fixed
    # response. Hold out the entire matched history / fault set for transfer.
    def block(p):
        return (p.prefix,p.observed) if hasattr(p,'prefix') else p.faults

    labels = [accepted(p) for p in jobs]
    fixed = most_common(labels)
    votes = [most_common(y for q,y in zip(jobs,labels,strict=True) if block(q)!=block(p))
             for p in jobs]
    bounds = {}
    if len({p.family for p in jobs})==1:
        bounds = dict(three_tested=ceiling(labels,3),plus_untested=ceiling(labels,4))
    return dict(**bounds,tasks=len(jobs),sets=len({frozenset(x) for x in labels}),
                best_constant=sum(fixed in x for x in labels),
                held_block=sum(answer in x for answer,x in zip(votes,labels,strict=True)))


def report():
    for bank in (PROGRAM,RETEST):
        jobs = [p for _,slot,p in bank.catalog() if slot['origin']=='blank']
        for cohort in [None,*sorted({p.family for p in jobs})]:
            group = [p for p in jobs if cohort is None or p.family==cohort]
            yield dict(panel=bank.stem,family=cohort,**blind(group))
    pairs = list(retest.comparison())
    yield dict(panel='retest',pairs=len(pairs),
               same=sum(x['warm_set']==x['cold_set'] for x in pairs),
               disjoint=sum(not x['intersection'] for x in pairs),
               disjoint_same_cost=sum(not x['intersection'] and x['warm_min']==x['cold_min']
                                      for x in pairs))
    for tag in ('open','vcs'):
        rows = [r for b in (PROGRAM,RETEST) for r in read(DATA/f'{b.stem}-{tag}.jsonl')]
        a,b = ('compile_s','simulation_s') if tag=='open' else ('compile_seconds','run_seconds')
        yield dict(tool=tag,jobs=len(rows),compile_s=round(sum(r[a] for r in rows),5),
                   run_s=round(sum(r[b] for r in rows),5))


def industry():
    path = DATA.parent/'selection'/'industry.jsonl'
    require(digest(path)=='815da6d8a0994ff7bbb4016c1b80afbd051ce4c99180632293b45da186d9a624',
            'Previous accounting changed')
    base, = read(path)
    increment = {}
    for bank in (PROGRAM,RETEST):
        bank.audit()
        for row in read(bank.receipts()[1]):
            for event,tool in [('compile','VCS'),('run','simv')]:
                require(row[event+'_exit']==0 and row[event+'_seconds']>0 and
                        len(row[event+'_sha256'])==64,'Missing event')
                increment.setdefault(tool,[]).append(row[event+'_seconds'])
    total = base['total']
    for tool,seconds in increment.items():
        total[tool]['jobs'] += len(seconds)
        total[tool]['seconds'] = round(total[tool]['seconds']+sum(seconds),4)
    return dict(total=total,previous=digest(path),controls={k:len(v) for k,v in increment.items()},
                **{k:base[k] for k in ('trial_bound','linked_files','submissions','root')})


def summarize(rows):
    table = {}
    for r,(meta,p,_,_) in zip(rows,roster(),strict=True):
        require(all(meta[k]==r[k] for k in ('task','problem','config','start')),'Wrong input')
        table[p.name,meta['start']] = r

    def pair(keys):
        items = [(table[a],table[b]) for a,b in keys]
        return dict(assigned=len(items),
                    binary=sum(a['reward'] is not None and b['reward'] is not None for a,b in items),
                    both=sum(a['reward']==b['reward']==1 for a,b in items),
                    first_only=sum(a['reward']==1 and b['reward']==0 for a,b in items),
                    second_only=sum(b['reward']==1 and a['reward']==0 for a,b in items),
                    identical=sum(a['source'] is not None and a['source']==b['source'] for a,b in items))

    def contrast(disjoint):
        return pair(((r['warm'],'blank'),(r['cold'],'blank')) for r in retest.comparison()
                    if (r['intersection']==0)==disjoint)

    return dict(status=dict(Counter(r['category'] for r in table.values())),
                warm_cold_disjoint=contrast(True),warm_cold_overlap=contrast(False),
                blank_repair=pair(((p.name,'blank'),(p.name,'diagnose')) for p in programs.design.objects()))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('prepare','score','report','export','industry'))
    cli.add_argument('path',type=Path)
    for flag in ('answers','prefix','out','codec'):
        cli.add_argument('--'+flag,type=Path)
    a = cli.parse_args()
    if a.action=='prepare':
        stream_pairs.prepare(a.path,roster)
    elif a.action=='score' and a.answers and a.out:
        rows = list(stream_pairs.measure(a.path,a.answers,a.prefix,roster))
        print(summarize(rows))
        print(freeze(a.out,rows))
    elif a.action=='industry':
        print(freeze(a.path,[industry()]))
    elif a.action=='report':
        print(freeze(a.path,report()))
    elif a.action=='export' and a.codec:
        rows = examples(s.chatml(a.codec),a.prefix)
        from .exposure import authorize
        authorize(rows,'production-test-v1')
        print(stream_product.stats(rows))
        print(freeze(a.path,rows))
    else:
        cli.error('Supply --answers and --out for score or --codec for export')

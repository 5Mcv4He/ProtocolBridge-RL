"""Offline receipt panel. Supply one isolated answer per input, never self-reported scores."""
from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
from pathlib import Path

from research.phase_iv6.coverage import digest,freeze,require
from .stream_entry import STREAMS,PROBES
from .stream_product import tasks
from .stream_audit import cohorts,design


def roster():
    cases = iter(tasks())
    for bank in (STREAMS,PROBES):
        for item,slot,p in bank.catalog():
            meta,job,engine = next(cases)
            require(job==p and bank.engine==engine and meta['start']==slot['origin'],'Panel drift')
            yield dict(meta,config=item['config'],suffix=Path(item['file']).suffix,
                       verifier=slot['verifier']),job,slot,bank
    require(next(cases,None) is None,'Unregistered assignment')


def prepare(root,assignments=roster):
    root.mkdir()
    for meta,_,slot,bank in assignments():
        bank.bind(slot,root/meta['problem'])


def measure(root,answers,prefix,assignments=roster):
    inputs = list(assignments())
    expected = {meta['problem']+meta['suffix'] for meta,_,_,_ in inputs}
    require({x.name for x in answers.iterdir()}<=expected,'Unexpected answer')
    for meta,p,slot,bank in inputs:
        key = meta['problem']
        require(all(digest(root/key/file)==slot[name] for file,name in
                    [('spec.md','spec'),(meta['file'],'initial')]),'Changed problem')
        path = answers/(key+meta['suffix'])
        row = dict(problem=key,config=meta['config'],task=p.name,start=meta['start'])
        require(not path.is_symlink(),'Unexpected link')
        if not path.exists():
            yield dict(row,category='missing',reward=None,source=None)
            continue
        require(path.is_file(),'Expected regular file')
        pin = digest(path)
        grade = bank.engine.Grade(p,prefix)
        r = grade.evaluate(path,'terminal')
        require(pin==r['source_sha256']==digest(path),'Changed answer')
        yield dict(row,source=pin,reward=r['reward'],category=r['category'])


def summarize(rows):
    table = {}
    counts = Counter()
    for (meta,p,_,_),r in zip(roster(),rows,strict=True):
        require(all(r[k]==meta[k] for k in ('problem','config','task','start')),'Missing or stale row')
        require((r['category']=='missing')==(r['source'] is None) and
                (r['reward'] is None and r['category'] in ('missing','invalid_submission') or
                 type(r['reward']) is int and r['reward']==int(r['category']=='pass')
                 and r['category'] in ('pass','transition_mismatch','insufficient_detection','compile_error')),
                'Unexpected score')
        table[p.name,meta['start']] = r
        counts[r['category']] += 1

    def pairs(keys):
        result = Counter()
        for a,b in keys:
            x,y = table[a],table[b]
            result['assigned'] += 1
            result['both_binary'] += x['reward'] is not None and y['reward'] is not None
            result['both_correct'] += x['reward']==y['reward']==1
            result['same_artifact'] += x['source'] is not None and x['source']==y['source']
        return dict(result)

    groups = list(cohorts())
    ret = {k:pairs(((p.name,k),(q.name,k)) for group in groups for p,q in combinations(group,2))
           for k in ('design','shared','rewrite','scaffold','compound')}
    return dict(status=dict(counts),other_spec=ret,
                same_behavior=pairs(((p.name,'shared'),(p.name,'rewrite')) for p in design.objects()),
                other_fault=pairs(((p.name,'shared'),(p.name,'state')) for p in design.objects()),
                design_vs_repair=pairs(((p.name,'design'),(p.name,'shared')) for p in design.objects()))


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','score'])
    parser.add_argument('root',type=Path)
    parser.add_argument('--answers',type=Path)
    parser.add_argument('--prefix',type=Path)
    parser.add_argument('--out',type=Path)
    a = parser.parse_args()
    if a.action=='prepare':
        prepare(a.root)
    elif a.answers and a.out:
        rows = list(measure(a.root,a.answers,a.prefix))
        print(summarize(rows))
        print(freeze(a.out,rows))
    else:
        parser.error('Provide --answers and --out')

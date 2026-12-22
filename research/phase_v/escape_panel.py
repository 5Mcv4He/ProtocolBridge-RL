"""Evaluate paired and single checker prompts without trusting supplied rewards."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import digest,freeze,read,require
from . import consume,escape_analysis,escape_compact,escape_entry as entry

SINGLE = escape_compact.SINGLE
VERSIONS = ('paired','single')


def roster():
    compact = consume.authenticated(entry.storage/'single.jsonl',SINGLE)
    for (item,slot,job),other in zip(entry.BANK.catalog(),compact,strict=True):
        require(item['key']==other['paired'] and slot['verifier']==other['verifier'] and
                other['name']==job.name and other['spec_sha256']==entry.design.study.rp.fingerprint(
                    escape_compact.spec(job)),'Different task material')
        for view in VERSIONS:
            single = view=='single'
            yield dict(problem=other['problem'] if single else item['key'],
                       spec=other['spec_sha256'] if single else slot['spec'],initial=slot['initial'],
                       family=job.family,group=job.group(),side=job.side,view=view,
                       verifier=slot['verifier']),job


def prepare(root):
    root.mkdir(parents=True)
    for meta,job in roster():
        folder = root/meta['problem']
        folder.mkdir()
        text = job.spec() if meta['view']=='paired' else escape_compact.spec(job)
        (folder/'spec.md').write_bytes(text.encode())
        (folder/'stimulus.json').write_bytes(job.source().encode())


def inputs(root):
    """Bind public files, but take answers only from a separate operator export."""
    index = {}
    for meta,job in roster():
        key = meta['problem']
        require(key not in index and all(digest(root/key/file)==meta[field]
            for file,field in [('spec.md','spec'),('stimulus.json','initial')]),'Changed public workspace')
        index[key] = meta,job
    require(len(index)==132,'Unpaired manifest')
    return index


def assess(index,submissions,prefix):
    """Missing file = no supplied result, distinct from an invalid delivered file."""
    keys = {p.name for p in submissions.iterdir()}
    require(keys<={key+'.json' for key in index},'Unexpected submission name')
    for key,(meta,job) in index.items():
        path = submissions/(key+'.json')
        if path.name not in keys:
            yield dict(meta,submitted=False,source=None,reward=None,category='missing')
            continue
        require(path.is_file() and not path.is_symlink(),'Expected a regular file')
        grade = entry.Grade(job,prefix)
        require(entry.v.api.digest(grade.files)==meta['verifier'],'Changed evaluator')
        before = digest(path)
        result = grade.evaluate(path,'terminal')
        require(before==result['source_sha256']==digest(path),'Changed answer')
        yield dict(meta,submitted=True,source=before,reward=result['reward'],category=result['category'])


def joint(pairs):
    scores = Counter()
    for first,second in pairs:
        require(first['problem']!=second['problem'] and first['group']==second['group'],'Unrelated problems')
        left,right = first['reward'],second['reward']
        scores['total'] += 1
        scores['both_binary'] += left is not None and right is not None
        scores['both_correct'] += left==right==1
        scores['first_only_correct'] += left==1 and right!=1
        scores['second_only_correct'] += left!=1 and right==1
        scores['neither_correct'] += left!=1 and right!=1
    return dict(scores)


def summarize(rows):
    groups = defaultdict(dict)
    seen = set()
    for row in rows:
        cell = row['view'],row['side']
        block = groups[row['group']]
        require(cell not in block and row['problem'] not in seen and
                (row['reward'] is None or (row['submitted'] is True and
                 type(row['reward']) is int and row['reward'] in (0,1))),'Invalid panel row')
        seen.add(row['problem'])
        block[cell] = row
    require(len(groups)==33 and all(set(block)=={(v,i) for v in VERSIONS for i in (0,1)}
            for block in groups.values()),'Missing paired assignment')
    def stats(view):
        rs = [b[view,i] for b in groups.values() for i in (0,1)]
        return dict(assigned=len(rs),submitted=sum(r['submitted'] for r in rs),
                    binary=sum(r['reward'] is not None for r in rs),
                    success=sum(r['reward']==1 for r in rs),
                    categories=dict(Counter(r['category'] for r in rs)),
                    change_checker=joint((b[view,0],b[view,1]) for b in groups.values()))
    return dict(views={v:stats(v) for v in VERSIONS},
                paired_then_single=joint((b['paired',i],b['single',i])
                                          for b in groups.values() for i in (0,1)),
                all_four=sum(all(x['reward']==1 for x in b.values()) for b in groups.values()))


def controls(index,prefix):
    """Operator-only positive and shortcut controls. No model is involved."""
    with TemporaryDirectory() as tmp:
        for policy in ('assigned','use_first','frequency'):
            folder = Path(tmp)/policy
            folder.mkdir()
            for key,(meta,job) in index.items():
                if policy=='assigned':
                    answer = job.answer()
                elif policy=='use_first':
                    answer = job.answer(0 if meta['view']=='paired' else job.side)
                else:
                    names = ['got_'+name for w,name in job.device.outputs]
                    counts = Counter(escape_analysis.syntax(job.codes[job.side]))
                    answer = dict(cycle=1,pin=max(names,key=lambda k:counts[k]),bit=0)
                (folder/(key+'.json')).write_bytes(entry.design.compact(answer).encode())
            yield dict(control=policy,**summarize(assess(index,folder,prefix)))


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest='action',required=True)
    build = cli.add_parser('prepare')
    build.add_argument('root',type=Path)
    check = cli.add_parser('controls')
    scores = cli.add_parser('evaluate')
    scores.add_argument('--answers',type=Path,required=True)
    for op in (check,scores):
        op.add_argument('root',type=Path)
        op.add_argument('out',type=Path)
        op.add_argument('--prefix',required=True,type=Path)
    args = parser.parse_args()
    if args.action=='prepare':
        prepare(args.root)
    elif args.action=='controls':
        print(freeze(args.out,controls(inputs(args.root),args.prefix)))
    else:
        records = list(assess(inputs(args.root),args.answers,args.prefix))
        args.out.mkdir(parents=True)
        pin = freeze(args.out/'scores.jsonl',records)
        print(freeze(args.out/'summary.jsonl',[dict(scores=pin,**summarize(records))]))

"""Follow-up after the single-patch audit. No per-case selection by grade."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze,require
from . import blind_rtl as base,consume,rule_pairs as rp,release


def combine(text,edits):
    votes = Counter((a,b) for change in edits for a,b in change if a and text.count(a)==1)
    blocks = []
    for old,new in sorted(votes,key=lambda k:(-votes[k],-len(k[0]),k)):
        i = text.index(old)
        j = i+len(old)
        if all(j<=start or end<=i for start,end,_ in blocks):
            blocks.append((i,j,new))
    for i,j,new in sorted(blocks,reverse=True):
        text = text[:i]+new+text[j:]
    return text,len(blocks)


def library(bank):
    d = bank.engine.design
    return [(p.name,p.source(k),base.patches(p.source(k),p.source(d.LEGAL[0])))
            for p in d.objects() for k in d.STARTS[2:]]


def attempt(bank,p,path,text,prefix):
    path.write_bytes(text.encode())
    grade = bank.engine.Grade(p,prefix)
    results = []
    for stage in ('terminal','heldout'):
        r = grade.evaluate(path,stage)
        require(r['source_sha256']==fingerprint(text),'File drift')
        results.append(r['category'])
    review = base.revision.apply(dict(task=p.name),path,dict(r,source=fingerprint(text)),prefix)
    results.append(review['category'])
    return dict(checks=results,passed=all(x=='pass' for x in results))


def run(root,prefix,transfer=False):
    sources = rp.drafts(root)
    rows = consume.authenticated(release.DATA/'results/rule-pairs.jsonl',rp.PIN)
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'target.sv'
        for (bank,left,right),row in zip(rp.pairs(),rows,strict=True):
            require(row['tasks']==[left.name,right.name],'Pair ordering changed')
            lib = library(bank)
            if transfer:
                omitted = {p.name for p in bank.engine.design.objects() if p.family==left.family}
                lib = [(t,b,e) for t,b,e in lib if t not in omitted]
            for p in (left,right):
                for arm in bank.engine.design.STARTS[2:]:
                    raw = p.source(arm)
                    result,n = combine(raw,[e for t,b,e in lib if t!=p.name and b!=raw])
                    yield dict(task=p.name,arm=arm,bank=bank.stem,initial=fingerprint(raw),
                               delivery=fingerprint(result),blocks=n,**attempt(bank,p,path,result,prefix))
            if row['parent']:
                parent = consume.single(r for r in sources[row['origin']] if r['trial']==row['parent'])
                raw = rp.input_text(parent)
            else:
                raw = left.source('compound')
            require(fingerprint(raw)==row['initial'],'Wrong start')
            result,n = combine(raw,[e for t,b,e in lib if t not in row['tasks'] and b!=raw])
            path.write_bytes(result.encode())
            both = []
            for p in (left,right):
                score = rp.score(row,bank,p,left,right,path,prefix)
                both.append(dict(checks=score['checks'],passed=score['reward']==1))
            yield dict(tasks=row['tasks'],bank=bank.stem,initial=row['initial'],parent=row['parent'],
                       delivery=fingerprint(result),blocks=n,paired=both)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    cli.add_argument('--transfer',action='store_true')
    args = cli.parse_args()
    print(freeze(args.out,run(args.root,args.prefix,args.transfer)))

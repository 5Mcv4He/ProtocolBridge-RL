"""Offline leave-one-task-out patch retrieval on complete clocked HDL. No target specification."""
from argparse import ArgumentParser
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze,require
from . import catalog,revision,workbench


def patches(before,after):
    a,b = before.splitlines(True),after.splitlines(True)
    return tuple((''.join(a[i:j]),''.join(b[k:l]))
                 for op,i,j,k,l in SequenceMatcher(None,a,b,autojunk=False).get_opcodes()
                 if op!='equal')


def predict(text,edits):
    # Match an entire changed block exactly once. Skip insertions and ambiguous contexts.
    votes = Counter()
    for change in edits:
        if all(old and text.count(old)==1 for old,new in change):
            result = text
            for old,new in change:
                result = result.replace(old,new,1)
            if result!=text:
                votes[result] += 1
    if not votes:
        return text,0
    candidate = min(votes,key=lambda x:(-votes[x],len(x),x))
    return candidate,votes[candidate]


def jobs():
    for name in sorted(catalog.CLOCKED):
        bank = workbench.BANKS[name]
        design = bank.engine.design
        tasks = []
        for item,s,p in bank.catalog():
            if s['origin'] in design.STARTS[2:]:
                raw = p.source(s['origin'])
                gold = p.source(design.LEGAL[0])
                tasks.append((p,s,raw,gold,patches(raw,gold)))
        for p,s,raw,gold,_ in tasks:
            # A stronger adversary knows labeled siblings of this generator. Neither
            # target arm nor target solution participates in choosing the patch.
            donors = [(edit,target) for other,slot,start,target,edit in tasks
                      if other.name!=p.name and start!=raw and slot['spec']!=s['spec']]
            candidate,n = predict(raw,[edit for edit,target in donors])
            yield bank,p,s,candidate,n,any(gold==target for _,target in donors)


def run(prefix):
    with TemporaryDirectory() as folder:
        path = Path(folder)/'target.sv'
        for bank,p,s,text,votes,duplicate in jobs():
            path.write_bytes(text.encode())
            grade = bank.engine.Grade(p,prefix)
            checks = {}
            for role in ('terminal','heldout'):
                result = grade.evaluate(path,role)
                require(result['source_sha256']==fingerprint(text),'File drift')
                checks[role] = result['category']
            checked = revision.apply(dict(task=p.name),path,dict(result,source=fingerprint(text)),prefix)
            checks['review'] = checked['category']
            yield dict(bank=bank.stem,task=p.name,observer=p.observer,arm=s['origin'],
                       initial=s['initial'],delivery=fingerprint(text),votes=votes,
                       duplicate_gold=duplicate,checks=checks,passed=all(v=='pass' for v in checks.values()))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    print(freeze(args.out,run(args.prefix)))

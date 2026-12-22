"""How often does syntax alone suffice? All assignments keep the original terminal check."""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint,require
from research.phase_iv6.coverage import freeze
from . import semantics
from .ownership import Grade,design,score
from .pin_faults import observe


def blind(text):
    """Assume elastic delivery and port-zero priority. Fix known unsafe updates."""
    return (text.replace('(|(ready & owed) ? owed : 0)','(ready & owed)')
            .replace("2'b00 /* TODO delivery */",'(ready & owed)')
            .replace("1'b0 /* TODO turnover */",'sent == owed')
            .replace('if (put) held','if (accept) held')
            .replace('if (|take) owner <= 2\'b00;', 'if (|take) owner <= take;')
            .replace('valid == 3 ? recent : valid;', "valid == 3 ? 2'b01 : valid;")
            .replace("2'b00 /* TODO tie */","2'b01"))


def cohorts():
    for family,rules in design.RULES.items():
        for obs in (False,True):
            yield [design.Stream(family,k,obs) for k in rules]


def conflicts(group):
    width = 1 if group[0].observer else sum(w for w,_ in group[0].outputs)
    rows = [list(score.common_rows(p)) for p in group]
    result = {}
    for i,j in combinations(range(len(group)),2):
        # Conflicting required words on byte-identical timed stimulus histories.
        pair = list(zip(rows[i],rows[j],strict=True))
        require(all(a[:-width]==b[:-width] for a,b in pair),'Condition visible on stimulus')
        diff = next(t for t,(a,b) in enumerate(pair) if a!=b)
        result[f'{group[i].mode}/{group[j].mode}'] = diff
    return result


def trace(p,text,prefix):
    """Collect every output bit. Grade does not use this diagnostic."""
    require(not Grade(p).policy(text),'Unsafe source')
    tb,mem,n = score.material(p,'terminal')
    width = 1 if p.observer else sum(w for w,_ in p.outputs)
    # Read one bit at a time using the existing one-bit observer sampler.
    components = []
    for j in range(width):
        changed = tb
        if width>1:
            changed = changed.replace(' actual;', ' actual_word;').replace('actual[','actual_word[')
            changed = changed.replace('integer i;',f'wire actual = actual_word[{j}];\ninteger i;')
        bits = observe((changed,mem,n),text,prefix)
        require(set(bits)<={'0','1'},'Indeterminate observation')
        components.append(bits)
    return [''.join(word) for word in zip(*reversed(components),strict=True)]


def changes(before,after,expected):
    a = {i for i,(x,y) in enumerate(zip(before,expected,strict=True)) if x!=y}
    b = {i for i,(x,y) in enumerate(zip(after,expected,strict=True)) if x!=y}
    return dict(samples=len(expected),before=len(a),fixed=len(a-b),regressed=len(b-a),
                remaining=len(b),first_cleared=bool(a) and min(a) not in b)


def check(p,k,prefix,tmp):
    original = p.source(k)
    candidate = blind(original)
    require(original!=candidate,'No repair attempted')
    grade = Grade(p,prefix)
    tmp.write_bytes(candidate.encode())
    verdict = grade.evaluate(tmp,'terminal')
    require(verdict['category'] in ('transition_mismatch','pass'),'Inconclusive baseline')
    width = 1 if p.observer else sum(w for w,_ in p.outputs)
    expected = [r[-width:] for r in score.material(p,'terminal')[1].splitlines()]
    before = trace(p,original,prefix)
    after = trace(p,candidate,prefix)
    delta = changes(before,after,expected)
    require(delta['before'] and (delta['remaining']==0)==bool(verdict['reward']),'Replay discrepancy')
    ident = semantics.identity(p.spec(),'target.sv',original,p.family,'stream-ownership-1',
                               p.family+'-'+p.mode,'scoreboard' if p.observer else 'design')
    return dict(task=p.name,start=k,identity=ident,original=fingerprint(original),
                candidate=fingerprint(candidate),reward=verdict['reward'],changes=delta,
                vectors=verdict['vectors'],response=semantics.key(before),patched=semantics.key(after))


def run(prefix):
    with TemporaryDirectory() as tmp:
        for group in cohorts():
            witnesses = conflicts(group)
            records = {}
            for k in design.STARTS[1:]:
                batch = [check(p,k,prefix,Path(tmp)/'target.sv') for p in group]
                if k!='state':
                    for name in ('original','candidate'):
                        require(len({r[name] for r in batch})==1,'Leaked policy')
                    require(sum(r['reward'] for r in batch)<=1,'Conflicting contracts passed')
                for row in batch:
                    if k=='rewrite':
                        other = records['shared',row['task']]
                        require(row['original']!=other['original'] and
                                row['response']==other['response'] and row['patched']==other['patched'],
                                'Expression pair not matched')
                    records[k,row['task']] = row
                    yield dict(row,conflicts=witnesses)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    print(freeze(args.out,list(run(args.prefix))))

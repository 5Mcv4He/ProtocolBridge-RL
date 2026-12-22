"""Matched engineering controls. Send only messages. All observations are diagnostic."""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze,read,require
from . import conflicts as cf,semantics as sem,shortcut
from .conflicts import design
from .portable import FILE,messages

SHARED = ('shared','rewrite','coupled','blank')


def enrollment():
    seen = set()
    for p in design.cells():
        for arm in design.ARMS:
            start = p.source(arm)
            role = {'blank':'design','complete':'completion'}.get(arm,'repair')
            m = sem.identity(p.spec(),FILE,start,p.family,'conflict-v1',p.name,role)
            require(m['problem'] not in seen,'Repeated problem')
            seen.add(m['problem'])
            yield p,arm,dict(m,arm=arm,partition='diagnostic',joint='conflict-v1')


def public(p,arm):
    return messages(p.spec(),FILE,p.source(arm),'')[:2]


def prompts():
    # IDs are for the dispatcher only. Do not expose the order or sibling answers.
    for p,arm,m in sorted(enrollment(),key=lambda t:t[2]['problem']):
        yield dict(problem=m['problem'],messages=public(p,arm))


def crossing(p):
    other = design.Cell(p.family,not p.policy)
    delta = [i for i,b in enumerate(p.space.rows) if p.expected(b)!=other.expected(b)]
    require(delta and all(not p.space.rows[i][0] for i in delta),'Vacuous or invalid contrast')
    return delta


def diagnosis(p,arm):
    draft = p.source(arm)
    if arm in ('blank','complete'):
        return {}
    old = cf.behavior(p,draft)
    goal = cf.truth(p)
    d = p.space.diagnose(goal,old,old)
    require(d['errors'],'Non-faulty draft')
    return dict(fault=p.space.signature(old),errors=len(d['errors']),ports=d['by_output'])


def manifest(encode):
    cells = list(enrollment())
    rows = []
    by_start = {}
    for p,arm,meta in cells:
        if arm in SHARED:
            require(p.source(arm)==design.Cell(p.family,not p.policy).source(arm),'Draft leakage')
        chat = public(p,arm)+[dict(role='assistant',content=p.source('good').strip())]
        fn = p.space.signature(cf.truth(p))
        ids = sem.identify(meta,chat,encode)
        by_start.setdefault(ids['initial'],set()).add(fn)
        rows.append(dict(ids,behavior=fn,separating_rows=len(crossing(p)),**diagnosis(p,arm)))
    sem.isolate(rows,strict=True)
    for r in rows:
        r['compatible_targets'] = len(by_start[r['initial']])
        # Some policy-swap faults ARE solutions to their sibling. Keep one partition.
        r['also_solution'] = r.get('fault') in {x['behavior'] for x in rows}
    unique = ('problem','prompt','initial','target','label','fault','behavior','contract','source','joint')
    return dict(rows=rows,distinct={k:len({r[k] for r in rows if k in r}) for k in unique},
                input_tokens=sum(r['length']-r['answer'] for r in rows),
                label_tokens=sum(r['answer'] for r in rows),
                unique_label_tokens=sum({r['label']:r['answer'] for r in rows}.values()),
                codec=sem.VOCAB,verifier=cf.Grade.identity())


def diff(p,a,b):
    if a is None or b is None:
        return {}
    delta = crossing(p)
    before = cf.truth(p)
    after = cf.truth(design.Cell(p.family,True))
    def at(cols,i):
        return tuple(x>>i&1 for x in cols)
    changed = [i for i in range(len(p.space.rows)) if at(a,i)!=at(b,i)]
    correct = sum(at(a,i)==at(before,i) and at(b,i)==at(after,i) for i in delta)
    return dict(changed=len(changed),outside=len(set(changed)-set(delta)),
                both_on_conflicts=correct,conflicts=len(delta),exact_response=correct==len(delta)
                and set(changed)==set(delta))


def summarize(candidates,prefix):
    """Require explicit null for a missing delivery. Infrastructure failure aborts comparison."""
    cf.audit()
    cells = list(enrollment())
    by_id = {}
    for row in candidates:
        require(set(row)=={'problem','answer'} and row['problem'] not in by_id and
                (row['answer'] is None or isinstance(row['answer'],str)),'Invalid or duplicate delivery')
        by_id[row['problem']] = row['answer']
    require(by_id.keys()=={m['problem'] for _,_,m in cells},'Incomplete or unrelated panel')
    details,answers,success = [],{},{}
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/FILE
        for p,arm,m in cells:
            text = by_id[m['problem']]
            score = dict(reward=None,category='not_submitted')
            fn = None
            changes = {}
            if text is not None:
                path.write_bytes(text.encode())
                score = cf.Grade(p,prefix).evaluate(path,'terminal')
                if score['reward'] is not None:
                    fn = cf.behavior(p,text)
                    require((fn==cf.truth(p))==(score['reward']==1),'Engine disagreement')
                    if arm not in ('complete','blank'):
                        d = p.space.diagnose(cf.truth(p),cf.behavior(p,p.source(arm)),fn)
                        changes = {k:len(d[k]) for k in ('before','fixed','regressed','errors')}
            answers[p,arm] = fn
            success[p,arm] = score['reward']==1
            details.append(dict(problem=m['problem'],contract=p.name,arm=arm,reward=score['reward'],
                                category=score['category'],source=score.get('source_sha256'),
                                behavior=p.space.signature(fn) if fn is not None else None,**changes))
    pairs = []
    for p in design.cells():
        def compare(q,a,b,kind):
            x,y = answers[p,a],answers[q,b]
            extra = diff(p,x,y) if p!=q else {}
            pairs.append(dict(contract=p.name,other=q.name,left=a,right=b,kind=kind,
                              first=success[p,a],second=success[q,b],both=success[p,a] and success[q,b],
                              same=None if x is None or y is None else x==y,**extra))
        for a,b in combinations(design.ARMS,2):
            compare(p,a,b,'equivalent_fault' if (a,b)==('shared','rewrite') else 'same_rule')
        if not p.policy:
            for a in SHARED:
                compare(design.Cell(p.family,True),a,a,'same_start')
    return dict(details=details,pairs=pairs,verifier=cf.Grade.identity())


def controls(kind):
    for p,arm,m in enrollment():
        if kind=='reference':
            text = p.source('alternate')
        else:
            text = dict(shortcut.blind(p.inputs,p.outputs,p.source(arm)))[kind]
        yield dict(problem=m['problem'],answer=text)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prompts','manifest','score','controls'])
    parser.add_argument('out',type=Path)
    parser.add_argument('--tokenizer',type=Path)
    parser.add_argument('--prefix',type=Path)
    parser.add_argument('--answers',type=Path)
    args = parser.parse_args()
    cf.audit()
    if args.action=='prompts':
        rows = prompts()
    elif args.action=='manifest':
        require(args.tokenizer,'Supply the pinned tokenizer')
        rows = [manifest(sem.chatml(args.tokenizer))]
    elif args.action=='score':
        require(args.answers,'Supply a complete answer file')
        rows = [summarize(read(args.answers),args.prefix)]
    else:
        cf.audit(args.prefix)
        rows = [dict(control=k,**summarize(controls(k),args.prefix))
                for k in ('reference','copy','negate_first','qualifier','zeros')]
    print(freeze(args.out,rows))

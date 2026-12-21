"""Behavior census of released one-bit controllers. Offline diagnostics only, no training export."""
from argparse import ArgumentParser
from collections import Counter
from functools import lru_cache
from itertools import product
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import require,freeze
from research.phase_iii.assignment_guard import allowed
from task_families.stereo_ingress import check,contract
from task_families.sampled_service import contract as service
from task_families.lin_service import logic
from . import consume,semantics as s,history

AUDIO = {c.name:c for c in contract.ports()}
SERVICE = {c.name:c for c in service.family()}


@lru_cache(maxsize=18)
def oracle(task):
    if task in AUDIO:
        c = AUDIO[task]
        space = s.Space(tuple(contract.INPUTS),tuple(contract.OUTPUTS),
                        tuple(b for b in product(range(2),repeat=13) if not (b[1] and b[2])))
        want = space.pack(check.isolated(c,b) for b in space.rows)
    else:
        c = SERVICE[task]
        space = s.Space(tuple(c.inputs),tuple(c.outputs),tuple(c.rows()))
        want = space.pack(c.expected(b) for b in space.rows)
    return space,want


@lru_cache(maxsize=2048)
def evaluate(task,content,extra=False):
    space,want = oracle(task)
    if extra:
        from research.phase_iii.admission_component import table
        space = s.Space(space.inputs+('arrived',),space.outputs,
                        tuple(b+(table()[i%8],) for i,b in enumerate(space.rows)))
    raw = content.encode()
    if not allowed(raw):
        return None
    try:
        return space.run(logic.parse(raw,space.inputs,space.outputs))
    except logic.Invalid:
        return None


def messages(spec,file,draft,target):
    system = ('You implement and repair digital hardware. Follow the supplied contract exactly. '
              'Return only the complete requested file contents, without Markdown or explanation.')
    user = f'{spec}\n\nCurrent {file}:\n{draft}\n\nReturn the complete repaired {file} only.'
    return [dict(role=role,content=text) for role,text in zip(('system','user','assistant'),
            (system,user,target.strip()),strict=True)]


def measure(doc,row,encode):
    task,file = row['task'],row['file']
    spec,draft = (doc['initial'][k] for k in ('spec.md',file))
    require(fingerprint(spec)==row['spec'] and fingerprint(draft)==row['initial'],'Start drift')
    space,want = oracle(task)
    meta = s.identity(spec,file,draft,row['family'],row['family'],task,'control')
    base = dict(meta,trial=row['trial'],joint=row['joint'],reward=row['reward'],
                reference=space.signature(want),submitted=row['submitted'],
                outside_panels=row['eligibility']['outside_panels'],status='missing')
    if not row['submitted']:
        return base
    target = doc['submission']
    require(fingerprint(target)==row['source'],'Version drift')
    base.update(s.identify(meta,messages(spec,file,draft,target),encode),file_hash=row['source'])
    extra = 'one-bit wire named arrived' in spec
    if task in SERVICE:
        require(spec.startswith(SERVICE[task].spec()),'Unexpected service rule')
    if task in AUDIO:
        require(spec==AUDIO[task].spec(),'Unexpected audio specification')
    after = evaluate(task,target,extra)
    if after is None:
        return dict(base,status='unparsed')
    old = evaluate(task,draft,extra)
    summary = space.diagnose(want,after if old is None else old,after)
    return dict(base,status='compared',actual=space.signature(after),rows=summary['total'],
                wrong=len(summary['errors']),fixed=None if old is None else len(summary['fixed']),
                regressions=None if old is None else len(summary['regressed']))


def inspect(base,root,pin,encode):
    scope = {r['trial']:r for r in consume.rows(root,pin) if r['phase']!='V' and
             r.get('family') in ('sampled_service','stereo_mailbox') and r.get('file')=='policy.sv'}
    found = {}
    for d in history.documents(base):
        t = d.get('trial') or d.get('slot',{}).get('trial')
        if t in scope:
            result = measure(d,scope[t],encode)
            require(found.setdefault(t,result)==result,'Conflicting export')
    require(found.keys()==scope.keys(),'Missing transcript')
    return [found[k] for k in sorted(found)]


def report(rows):
    def count(group):
        actual = [x for x in group if x['status']=='compared']
        distinct = {k:len({r[k] for r in group if k in r}) for k in
                    ('problem','normalized','initial','source','joint','contract','template','input',
                     'file_hash','target','text_label','prompt','label','reference','actual')}
        return dict(rows=len(group),distinct=distinct,outside_panels=sum(r['outside_panels'] for r in group),
                    status=Counter(r['status'] for r in group),near_miss=sum(0<r['wrong']<=5 for r in actual),
                    fixed_and_lost=sum(bool(r['fixed'] and r['regressions']) for r in actual),
                    discordant=sum(r['reward']!=(r['wrong']==0) for r in actual))
    return {name:dict(all=count(group),positive=count([r for r in group if r['reward']==1]))
            for name in sorted({r['source'] for r in rows})
            for group in [[r for r in rows if r['source']==name]]}


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    for name in ('base','root','tokenizer','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--sha256',required=True)
    args = p.parse_args()
    rows = inspect(args.base,args.root,args.sha256,s.chatml(args.tokenizer))
    args.output.mkdir(exist_ok=False)
    pin = freeze(args.output/'census.jsonl',rows)
    print(freeze(args.output/'summary.jsonl',[dict(root=args.sha256,census=pin,vocabulary=s.VOCAB,
                                                  template=s.TEMPLATE,result=report(rows))]))

"""Overlay the page and audio review on the original Phase V ledger without changing its rewards."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6 import stability
from research.phase_iv6.coverage import digest,freeze,require
from . import boundary_checks as gate, consume, outcomes, product, revision

DATA = gate.pins.DATA
BASE = gate.pins.V
LABEL = 'mailbox_boundary_mismatch'
PINS = {
    'windows':'2882f8f699f76322f6095a2a849f7480e1bf06ed41865d72c08db2ea1ebf7ae2',
    'windows-vcs':'57b7c67cf918daeb560f61cdb3d881ade5994d728571922b1516bc08780bd727',
    'combined':'df844151365f5c0db3c0ea4994cd741f80ea3117512476647354bd34aa5128e2',
    'combined-vcs':'848f5bdb481f5f07ab79ac31dad6f09d664ef6d752e21c9e144c8d15f099ec20',
}


def records(name):
    return consume.authenticated(DATA/(name+'.jsonl'),PINS[name])


def validate(root,prefix):
    from .clocked_audit import check_event
    for name,expanded in [('windows',False),('combined',True)]:
        for (info,_,_),rec in zip(gate.industrial(root,prefix,expanded),records(name+'-vcs'),strict=True):
            list(check_event(info,rec))
        require(list(records(name))==list(gate.review(root,prefix,expanded)),'Reproduction failed '+name)


def additional(task,src,result,prefix):
    if task not in gate.targets() or result['reward']!=1:
        return result
    controls = [r for r in records('combined') if r['task']==task and 'control' in r]
    check = gate.inspect(task,src.read_bytes().decode(),prefix,True)
    require(check['source']==digest(src)==result['source'],'Changed candidate')
    require(len(controls)==2 and all(r['status']=='pass' and all(
        check[k]==r[k] for k in ('vectors','bench','length')) for r in controls),'Gate drift')
    require(check['status'] in ('pass','counterexample'),'Inconclusive boundary check')
    passed = check['status']=='pass'
    return dict(result,prior_reward=1,method=gate.VERSION,boundary_check=check,
                reward=int(passed),category=result['category'] if passed else LABEL)


def apply(row,src,verdict,prefix):
    return additional(row['task'],src,revision.apply(row,src,verdict,prefix),prefix)


def build(root,out,prefix):
    summary = BASE.validate()[0]
    validate(root,prefix)
    rows = list(consume.rows(root,BASE.current))
    index = {x['trial']:x for x in records('combined') if 'trial' in x}
    require(set(index)=={r['trial'] for r in rows if r['phase']=='V' and
                         r['task'] in gate.targets() and r['reward']==1},'Enrollment drift')
    views,judged,changes = [],[],[]
    for r in rows:
        view = r.pop('eligibility')
        views.append(view)
        if r['phase']!='V':
            continue
        check = index.get(r['trial'])
        if check:
            require(check['source']==r['source'] and check['task']==r['task'] and
                    r['current_reward']==check['current'],'Changed enrollment')
            r['boundary_check'] = check['status']
            if check['status']=='counterexample' and r['current_reward']==1:
                require(r['study_role']=='development','Recompute formal panel before publication')
                r.update(current_reward=0,current_category=LABEL,current_repair=False)
                view.update(positive_for_review=False,outside_reserve=False,outside_panels=False,
                            exclusions=view['exclusions']+[LABEL])
                changes.append(r['trial'])
        judged.append(dict(r,reward=r['current_reward'],category=r['current_category'],
                           repair=r['current_repair'],candidate=r['candidate'] and r['current_reward']==1))
    require(sorted(changes)==sorted(gate.CASES+gate.MORE),'Drift in list of revoked awards')
    out.mkdir(parents=True)
    files = dict(summary['files'])
    for key in list(files):
        if key not in ('ledger','eligibility'):
            freeze(out/(key+'.jsonl'),consume.authenticated(root/(key+'.jsonl'),files[key]))
            require(digest(out/(key+'.jsonl'))==files[key],'Changed predecessor')
    files.update(ledger=freeze(out/'ledger.jsonl',rows),eligibility=freeze(out/'eligibility.jsonl',views),
                 boundaries=freeze(out/'boundaries.jsonl',index.values()))
    report = dict(summary,revision=gate.VERSION,review_of=BASE.current,changes=changes,
                  conflicts=summary['conflicts']+changes,files=files,current=stability.rates(judged),
                  all_views=product.usage(views),new_views=product.usage([x for x in views if x['phase']=='V']))
    return freeze(out/'summary.jsonl',[report])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    pin = build(args.root,args.out/'revised',args.prefix)
    print(pin)
    print(outcomes.build(args.out/'revised',pin,args.out/'results'))

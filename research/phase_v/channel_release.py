"""Extend the channel review to every eligible submission and refresh the formal baseline."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6 import stability
from research.phase_iv6.coverage import digest,freeze,require
from . import (benchmark, boundary_release, channel_change as gate, clocked_audit, consume,
               outcomes, product, stereo_entry)

DATA = stereo_entry.DATA
PINS = {'changes':'6842f16be9d84a4aaa17814191e95119786ddb6663e28b77453c5e22d1d95601',
        'changes-vcs':'16dff3cb7205486bb84418bdcb2c3039abe76c4cc974c4cd694a90c02cec586a'}


def records(name):
    return list(consume.authenticated(DATA/(name+'.jsonl'),PINS[name]))


def validate(root,prefix):
    rows = records('changes')
    require(rows==list(gate.review(root,prefix)),'Changed review')
    for (info,m,src),r in zip(gate.jobs(root,rows),records('changes-vcs'),strict=True):
        list(clocked_audit.check_event(info,r))
        gate.verify(info,gate.sim.challenge.simulate(prefix,m,src))
    return rows


def additional(task,src,verdict,prefix):
    if task not in gate.targets() or verdict['reward']!=1:
        return verdict
    controls = [r for r in records('changes') if r['task']==task and 'control' in r]
    check = gate.inspect(task,src.read_bytes().decode(),prefix)
    require(check['source']==digest(src)==verdict['source'],'Changed submission')
    require(len(controls)==3 and all((r['status']=='pass')==(r['control']!='compound') and
            all(check[k]==r[k] for k in ('vectors','bench','length')) for r in controls),
            'Mismatched channel controls')
    passed = check['status']=='pass'
    return dict(verdict,method=gate.VERSION,channel_check=check,reward=int(passed),
                category=verdict['category'] if passed else gate.LABEL)


def apply(row,src,verdict,prefix):
    return additional(row['task'],src,boundary_release.apply(row,src,verdict,prefix),prefix)


def standard(rows):
    panel = {r['trial']:r for r in records('changes') if r.get('role')=='standard'}
    result = []
    for r in rows:
        item = panel.pop(r['trial'],None)
        if item:
            require(r['task']==item['task'] and r['reward']==item['prior'] and
                    r['source']==item['source'],'Changed standard cohort')
            if item['status']=='counterexample' and r['reward']==1:
                r = dict(r,reward=0,category=gate.LABEL,candidate=False,repair=False)
        result.append(r)
    require(not panel,'Lost standard trials')
    return result


def build(root,out,prefix):
    summary = gate.V.validate()[0]
    inputs = validate(root,prefix)
    rows = list(consume.rows(root,gate.V.current))
    index = {x['trial']:x for x in inputs if 'trial' in x}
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
            require((check['source'],check['task'],check['prior'])==
                    (r['source'],r['task'],r['current_reward']),'Changed prior')
            r['channel_check'] = check['status']
            if check['status']=='counterexample' and r['current_reward']==1:
                r.update(current_reward=0,current_category=gate.LABEL,current_repair=False)
                view.update(positive_for_review=False,outside_reserve=False,outside_panels=False,
                            exclusions=view['exclusions']+[gate.LABEL])
                changes.append(r['trial'])
        judged.append(dict(r,reward=r['current_reward'],category=r['current_category'],
                           repair=r['current_repair'],candidate=r['candidate'] and r['current_reward']==1))
    formal = [r for r in judged if r['study_role']=='standard']
    require([r['trial'] for r in formal if r['trial'] in changes]==[gate.TRIAL] and len(changes)==11,
            'Changed award set')
    out.mkdir(parents=True)
    files = dict(summary['files'])
    for key in set(files)-{'ledger','eligibility','current_scores'}:
        freeze(out/(key+'.jsonl'),consume.authenticated(root/(key+'.jsonl'),files[key]))
        require(digest(out/(key+'.jsonl'))==files[key],'Changed predecessor')
    files.update(ledger=freeze(out/'ledger.jsonl',rows),eligibility=freeze(out/'eligibility.jsonl',views),
                 channels=freeze(out/'channels.jsonl',index.values()),
                 current_scores=freeze(out/'current_scores.jsonl',[benchmark.report(formal)]))
    report = dict(summary,revision=gate.VERSION,review_of=gate.V.current,changes=changes,
                  conflicts=summary['conflicts']+changes,files=files,current=stability.rates(judged),
                  all_views=product.usage(views),new_views=product.usage([x for x in views if x['phase']=='V']))
    return freeze(out/'summary.jsonl',[report])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for k in ('prior','out','prefix'):
        cli.add_argument(k,type=Path)
    args = cli.parse_args()
    pin = build(args.prior,args.out/'revised',args.prefix)
    print(pin,flush=True)
    print(outcomes.build(args.out/'revised',pin,args.out/'results'))

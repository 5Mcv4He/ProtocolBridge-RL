"""Which submitted timing inequalities failed? No inference about internal reasoning."""
from collections import Counter,defaultdict
from . import timing,consumer
from .matched import require


def inspect(p,text):
    try:
        data = timing.check.jobs.parse(text.encode())
    except (ValueError,RecursionError):
        return None
    results = timing.check.margins(p,data,'terminal')
    bad = set()
    for port,values in results.items():
        for mode,slack in zip(('hold','setup'),values,strict=True):
            if slack:
                side = 'input' if port in 'ab' else 'output'
                bad.add((side,port,mode,'unsafe' if slack<0 else 'pessimistic'))
    return bad


def report(items=None):
    if items is None:
        items = consumer.read('timing',set())
    summary = defaultdict(Counter)
    causes = defaultdict(Counter)
    targets = {p.name:p for p in timing.design.targets()}
    for r,d in items:
        slot = d['slot']
        p = targets[r['task']]
        key = slot['origin']
        keys = [key,p.name.split('_')[-1],p.name+'/'+key]
        for k in keys:
            summary[k]['records'] += 1
            summary[k]['tokens'] += r['tokens']
            summary[k]['submitted'] += r['submitted']
            summary[k]['repair'] += r['repair']
            summary[k]['untested'] += r['untested']
            summary[k]['success'] += r['reward']==1
            summary[k]['null'] += r['reward'] is None
        if not r['submitted']:
            continue
        defects = inspect(p,d['submission'])
        require((None if defects is None else int(not defects))==r['reward'],'Disputed timing verdict')
        if defects is None:
            continue
        original = inspect(p,d['initial']['constraints.json'])
        lost = ({v[:3] for v in defects}-{v[:3] for v in original}) if original is not None else None
        for k in keys:
            summary[k]['valid'] += 1
            summary[k]['regressed_bound'] += bool(lost)
            for label in {side+'_'+mode for side,port,mode,reason in defects}:
                causes[k][label] += 1
            for meaning in {reason for _,_,_,reason in defects}:
                causes[k][meaning] += 1
    return dict(by_group=dict(summary),overlapping_errors=dict(causes))


def guidance_results(items,*,substitute=False):
    from . import guidance,study,terms
    arms = terms.FORMS if substitute else guidance.POLICIES
    contrasts = ([('substitution',(-1,0,1)),('names',(-1,1,0))] if substitute else
                 [('labels',(-.5,.5,-.5,.5)),('rules',(-.5,-.5,.5,.5)),
                  ('interaction',(1,-1,-1,1))])
    from .report import strata
    from .matched import fingerprint
    targets = {p.name:p for p in timing.design.targets()}
    rows = []
    outcomes = defaultdict(Counter)
    for r,d in items:
        s = d['slot']
        p = targets[s['task']]
        policy = s['policy']
        text = d['initial']['constraints.json']
        with_rules = policy in ('rules','both')
        spec = p.spec()+(guidance.GUIDE if with_rules else '')
        if substitute:
            require(policy=='both' and not p.name.endswith('_ideal'),'Unexpected help')
            spec = terms.specification(p,s['display'])
        require(d['initial']['spec.md']==spec and text==p.start(s['origin']),'Unmatched inputs')
        observed = False
        for e in d['trace']:
            if not e['executed']:
                continue
            if e['action']['tool']=='edit':
                text = e['action']['content']
            if e['action']['tool']=='test':
                z = e['observation']
                expected = (guidance.labels(p,text) if policy in ('labels','both')
                            and z['status']=='FAIL' else None)
                require(z.get('nontight_or_unsafe_bounds')==expected and
                        z['source_sha256']==fingerprint(text),'Changed label exposure')
                observed |= bool(expected and e['observation_delivered'])
        if substitute:
            policy = s['display']
        key = s['origin']+'/'+policy
        c = outcomes[key]
        c['received_labels'] += observed
        if 'submission' in d:
            errors = inspect(p,d['submission'])
            require(text==d['submission'] and r['reward']==(None if errors is None else int(not errors)),
                    'Inconsistent timing result')
            if errors is not None:
                c['valid'] += 1
                c['correct_fields'] += 8-len(errors)
                if substitute and len(p.modes)>1:
                    actual = timing.check.jobs.parse(text.encode())
                    for side,port,phase,_ in errors:
                        i = 'abyz'.index(port)
                        j = int(phase=='setup')
                        matches = any(actual[port][j]==m[i].budget(side=='output')[j]
                                      for m in p.modes)
                        c['wrong_matches_one_mode' if matches else 'wrong_outside_modes'] += 1
                if s['origin']=='hold':
                    c['lost_correct'] += any((a,b)!=('output','hold') for a,_,b,_ in errors)
        rows.append(dict(r,policy=policy,block=s['block'],judge=s['verifier'],
                         family=p.name.split('_')[1],task=s['block']))
    cells = strata(rows,['block'])
    require(len(cells)==(8 if substitute else 12) and all(Counter(z['policy'] for z in g)==Counter(arms*5)
            and len({(z['judge'],str(sorted(z['limits'].items()))) for z in g})==1
            for g in cells.values()),'Changed cells')
    for (origin,policy),group in strata(rows,['activity','policy']).items():
        outcomes[origin+'/'+policy].update({k:v for k,v in study.describe(group).items()
                                           if k in ('records','success','failed','submitted','null',
                                                    'untested','tokens','repair')})
    return dict(cells=dict(outcomes),contrasts={
        k:study.difference(rows,'policy',dict(zip(arms,weights,strict=True)))
        for k,weights in contrasts})


def guided_sample(items,*,nonideal=False):
    """First judged file per design and outcome, in frozen order. No success-rate inference."""
    cases = {}
    for row,doc in items:
        if row['reward'] is not None:
            cases.setdefault((row['task'],row['reward']),(row,doc))
    expected = {p.name for p in timing.design.targets() if not nonideal or not p.name.endswith('_ideal')}
    require({k for k,_ in cases}==expected,
            'Incomplete guide measurement panel')
    return cases


def confirm_measured(items,checks,*,guided=False,nonideal=False):
    """First valid blank and hold submission per profile in frozen order, including failures."""
    first = {}
    for r,d in items:
        if r['activity'] in ('blank','hold') and r['reward'] is not None:
            first.setdefault((r['task'],r['activity']),(r,d))
    if guided:
        first = guided_sample(items,nonideal=nonideal)
    require(len(first)==len(checks) and (guided or len(first)==12),'Missing industrial submissions')
    for x in checks:
        key = (x['task'],x['reward'] if guided else x['origin'])
        require(key in first,'Repeated or missing industrial sample')
        r,d = first.pop(key)
        require(r['activity']==x['origin'],'Wrong starting point')
        raw = d['submission'].encode()
        from .matched import fingerprint
        require(x['trial']==r['trial'] and x['role']=='terminal'
                and x['artifact']==r['source']==fingerprint(d['submission'])
                and x['reward']==r['reward'] and x['measured']==timing.check.jobs.parse(raw)
                and x['sdc']==fingerprint(timing.check.jobs.render(raw).decode())
                and len(x['logs'])==2 and x['checks']==8,'Changed applied delay')
    return len(checks)

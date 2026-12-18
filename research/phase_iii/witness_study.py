"""Replay receiver failure derivatives without external services or vendor tooling."""
from collections import Counter
from . import witness as w, pin_report, exchange
from .witness import v, require, receiver


def verdict(case, text):
    words = case.parse(text.encode())
    if words is None:
        return None
    return int(all(k in xs for k,xs in zip(words,case.solutions().values())))


def audit(path, pins=False):
    cases = {c.name:c for c in w.catalog()}
    slots = list((pin_report if pins else w).allocation(list(cases.values())))
    require({s['trial'] for s in slots}=={f.stem for f in path.glob('*.json')}, 'Cohort drift')
    seen = set()
    for slot in slots:
        data = v.read(path/(slot['trial']+'.json'))
        require(data['slot']==slot,'Changed study')
        row = exchange.replay(data)
        for item in data['calls']:
            key = item['response']['id']
            require(key not in seen, 'Reused response')
            seen.add(key)
        c = cases[row['task']]
        text = c.input(False)
        require(data['initial']=={'spec.md':c.spec(),'witness.json':text}, 'Wrong defect')
        attempted = []
        versions = set()
        delivered = 0
        for e in data['trace']:
            if not e['executed']:
                continue
            a,z = e['action'],e['observation']
            if a['tool']=='edit':
                text = a['content']
            if a['tool']=='test':
                ok = verdict(c,text)
                require(z['status']=={None:'INVALID',0:'FAIL',1:'PASS'}[ok], 'Public disagreement')
                attempted.append(ok)
                versions.add(text)
                if e['observation_delivered'] and 'public_input' in z:
                    delivered += 1
        result = verdict(c,text) if row['submitted'] else None
        require(result==row['reward'] and row['category']==(
            {None:'invalid_submission',0:'insufficient_detection',1:'pass'}[result]
            if row['submitted'] else 'agent_incomplete'), 'Unconfirmed delivery')
        yield dict(row,valid=int(result is not None),success=int(result==1),
                   invalid_tests=attempted.count(None),retests=len(attempted)-len(versions),
                   issue=None if row['category']!='invalid_submission' else
                   pin_report.report(c,text.encode(),False)['rule'],diagnostics=delivered)


def counts(rows):
    sums = {k:round(sum(r[k] for r in rows),3) for k in
            ('valid','success','submitted','submitted_untested','repair_opportunity_chain',
             'tests','invalid_tests','retests','diagnostics','requests','tokens',
             'cache_tokens','grade_seconds','seconds')}
    return dict(n=len(rows),objects=len({r['kind'] for r in rows}),
                parents=len({r['origin'] for r in rows}),**sums)


def study(rows):
    groups = {'all':counts(rows)}
    for g in w.GOALS:
        groups[g] = counts([r for r in rows if r['goal']==g])
    for name in sorted({k for r in rows for k in r['policies']}):
        groups[name] = counts([r for r in rows if name in r['policies']])
    groups['invalid'] = dict(Counter(r['issue'] for r in rows if r['issue']))
    return groups


if __name__=='__main__':
    for name in ('witnesses','pin-study'):
        folder = receiver.ROOT/name
        if folder.exists():
            rows = list(audit(folder,name=='pin-study'))
            for arm in sorted({r['arm'] for r in rows}):
                print(name,arm,w.json.dumps(study([r for r in rows if r['arm']==arm]),indent=2))

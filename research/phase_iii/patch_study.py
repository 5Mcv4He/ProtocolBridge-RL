"""Bounded stimulus optimization on two real, previously tested revisions."""
from collections import Counter
import argparse
import json
from pathlib import Path

from task_families.patch_review import verify
from . import regressions as tasks, exchange
from .exchange import v,require,fingerprint

ROOT = tasks.ROOT


def check(t,text,role,z):
    require(z['evaluation_role']==role and z['source_sha256']==fingerprint(text),
            'Source or role drift')
    x = t.parse(text.encode())
    if x is None:
        require(z['category']=='invalid_submission' and z['reward'] is None and
                not z['verification_complete'],'Invalid format counted as detection')
        return 'invalid'
    cause = verify.direction(t,x)
    proof = verify.activity(t,x,role,simulate=False)
    require(z['verification_complete'] and z['checked']==1 and z['reward']==int(cause=='pass')
            and z['category']==('pass' if cause=='pass' else 'insufficient_detection')
            and z['evidence_sha256']==v.api.digest([t.name,x,cause,proof['vectors']]),
            'Unbound stimulus or result')
    return cause


def activity(t,x,role,z,simulate,prefix):
    expected = verify.activity(t,x,role,prefix,simulate)
    expected.pop('observation',None)
    obs = z['observation']
    require(expected.items()<=z.items() and obs['observations']==expected['checked']
            and obs['status']=='pass' and min(obs['compile_s'],obs['simulation_s'])>0,
            'Incomplete HDL check')
    return obs['compile_s']+obs['simulation_s']


def gate(census,controls,simulate=False,prefix=None):
    bank = tasks.inventory()
    seconds = 0
    for t,z in zip(bank.values(),census,strict=True):
        require(z['parent']==t.parent and z['acceptance']==tasks.acceptance(t)
                and z['minimum']==verify.distance(t),'Unbound objective')
        seconds += activity(t,None,'terminal',z,simulate,prefix)
    source = {(r['trial'],r['tag']):r for r in controls}
    require(len(source)==len(controls)==180,'Unbalanced controls')
    selected = tasks.selected()
    require(len(selected)==len({tasks.acceptance(t) for t in selected})==18,
            'Equivalent objectives selected twice')
    for s in tasks.allocation():
        if s['block']:
            continue
        t = bank[s['task']]
        far = max(t.changes,key=t.changes.get)
        close = min(t.changes,key=t.changes.get)
        for tag,x,cause in [('initial',t.target,'prior_wrong'),('far',far,'far'),
                            ('wrong',far,'far'),('fixed',close,'pass'),('terminal',close,'pass')]:
            role = 'terminal' if tag in ('wrong','terminal') else 'public'
            row = source[s['trial'],tag]
            z = row['grade']
            require(row['condition']==s['condition'] and z['verifier']==s['verifier']
                    and z['task_id']==s['task'] and check(t,t.encode(x),role,z)==cause==z['cause'],
                    'Control not specific to intended fault')
            seconds += activity(t,x,role,z,simulate,prefix)
    return dict(eligible=len(bank),languages=len({z['acceptance'] for z in census}),
                words=sum(z['checked'] for z in census),seconds=round(seconds,4),
                selected=len(selected),checks=len(controls))


def measure(d):
    r = exchange.replay(d)
    t = tasks.inventory()[r['task']]
    src = t.encode(t.target)
    require(d['initial']=={'spec.md':t.spec(r['arm']=='B'),'witness.json':src},
            'Different starting point')
    attempts = []
    for e in d['trace']:
        if not e['executed']:
            continue
        a = e['action']
        if a['tool']=='edit':
            src = a['content']
        if a['tool']=='test':
            require('cause' not in e['observation'],'Private analysis disclosed')
            attempts.append(check(t,src,'public',d['public'][f"public-{e['action_index']:02d}"]))
    final = check(t,src,'terminal',d['terminal']) if r['submitted'] else 'missing'
    return dict(r,success=int(final=='pass'),outcome=final,distance=t.minimum,
                found=int(final in ('pass','far')),invalid=attempts.count('invalid'),
                first_success=int(bool(attempts) and attempts[0]=='pass'))


def audit(folder):
    seen = set()
    slots = list(tasks.allocation())
    require(len(slots)==72 and {p.stem for p in folder.glob('*.json')}=={s['trial'] for s in slots},
            'Incomplete study')
    for s in slots:
        d = v.read(folder/(s['trial']+'.json'))
        require(d['slot']==s,'Wrong treatment')
        for item in d['calls']:
            uid = item['response']['id']
            require(uid not in seen,'Reused response')
            seen.add(uid)
        yield measure(d)


def compare(rows):
    index = {}
    result = {}
    for arm in 'AB':
        g = [r for r in rows if r['arm']==arm]
        index[arm] = {(r['task'],r['block']):r for r in g}
        require(len(index[arm])==len(g)==36,'Incomplete arm')
        result[arm] = dict(outcomes=Counter(r['outcome'] for r in g),
            blocks=[sum(r['success'] for r in g if r['block']==b) for b in (0,1)],
            **{k:round(sum(r[k] for r in g),4) for k in (
                'submitted','requests','first_success','tests','success','found','invalid',
                'tokens','seconds','grade_seconds','repair_opportunity_chain','submitted_untested')})
    gains = Counter()
    paired = {}
    for k,a in index['A'].items():
        b = index['B'][k]
        require(all(a[n]==b[n] for n in ('task','initial','verifier','feedback','limits','origin'))
                and a['spec']!=b['spec'],'Mismatched arms')
        gains[a['task']] += b['success']-a['success']
        for level in ('all',a['profile_source'],'one' if a['distance']==1 else 'several'):
            paired.setdefault(level,Counter()).update(pairs=1,a=a['success'],b=b['success'],
                        gained=int(a['success']<b['success']),lost=int(b['success']<a['success']))
    return dict(result,paired=paired,net_per_pair_of_circuits=Counter(gains.values()))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--prefix',type=Path)
    opt = parser.parse_args()
    print(gate(**v.read(ROOT/'patch-controls.json'),simulate=opt.simulate,prefix=opt.prefix))
    if (ROOT/'patch-study').exists():
        print(json.dumps(compare(list(audit(ROOT/'patch-study'))),indent=2))

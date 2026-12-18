"""Review the amended gate without publishing role inputs or any holdout result."""
from functools import lru_cache
import json
import re

from . import routing_study as study, exchange
from .exchange import require, v, fingerprint
from .routing_study import ROOT, gate


def summarize(folder):
    """Trusted operator, only after Guard.replay and exchange.project."""
    r = v.read(folder/'result.json')
    primary = v.read(folder/'original/result.json')
    extra = {}
    for mode, digest in r['supplement'].items():
        f = folder/mode/'result.json'
        require(v.sha(f)==digest, 'Unmatched supplement')
        z = v.read(f)
        fields = ('source','status','observations','index','check','run_exit','compile_exit',
                  'compile_seconds','run_seconds','bench','vectors','run_sha256','compile_sha256')
        extra[mode] = dict(receipt=digest,**{k:z[k] for k in fields if k in z})
    return dict(ownership=r['ownership'],role=r['evaluation_role'],source=r['source_sha256'],
                input_digest=r['frozen_input_sha256'],primary=primary['reward'],
                category=primary['category'],count=len(primary['cases']),
                required=len(primary['required_cases']),checks=extra,
                activity=[primary.get(k) for k in ('planned','checked','aborted')],
                receipt=v.sha(folder/'result.json'))


@lru_cache(maxsize=1)
def bindings():
    items = v.read(ROOT/'router-qualification.json')
    study.qualifications(items)
    plans = gate.router.plans()
    return {r['binding']['task']:(r['binding'],gate.router.challenges(
        plans[r['binding']['task']]['table'])) for r in items}


def check(slot,role,receipt,z):
    binding, jobs = bindings()[slot['task']]
    require(z['ownership']==slot['verifier']==v.api.digest(binding)
            and z['source']==receipt['source_sha256'] and z['role']==role
            and receipt.get('evaluation_role')==role
            and z['input_digest']==binding['roles'][role]
            and re.fullmatch('[a-f0-9]{64}',z['receipt']), 'Unbound role')
    reward = z['primary']
    if reward!=1:
        require(not z['checks'] and receipt['reward']==reward and
                receipt['category']==z['category'], 'Overridden primary failure')
        return
    planned,done,aborted = z['activity']
    require(z['category']=='pass' and planned==done+aborted and done>0 and aborted>=0
            and receipt['checked']==done and z['required']==z['count']==(
                27 if role=='terminal' else 22) and set(z['checks'])==set(jobs),
            'Incomplete primary or missing supplemental checks')
    for mode,(tb,vectors,n) in jobs.items():
        r = z['checks'][mode]
        require(r['source']==z['source'] and r['bench']==fingerprint(tb)
                and r['vectors']==fingerprint(vectors) and r['compile_exit']==r['run_exit']==0
                and min(r['compile_seconds'],r['run_seconds'])>0 and all(
                    re.fullmatch('[a-f0-9]{64}',r[k]) for k in ('compile_sha256','run_sha256','receipt')),
                'Unbound supplementary run')
        if r['status']=='pass':
            require(r['observations']==n,'Incomplete pin check')
        else:
            require(r['status']=='counterexample' and r['check'] and 0<=r['index']<n,
                    'Nonfunctional error')
            reward = 0
    require(receipt['reward']==reward and receipt['verification_complete']==bool(reward)
            and receipt['category']==('pass' if reward else 'transaction_functional_error'),
            'Conjunction not enforced')


def verify(data,slot,record):
    require(data['slot']==slot and record['seal']==data['seal'],'Wrong starting point or seal')
    row = exchange.replay(data)
    roles = dict(data['public'])
    if row['submitted']:
        roles['terminal'] = data['terminal']
    require(set(record['roles'])==set(roles),'Unbound role set')
    for k,value in roles.items():
        check(slot,'terminal' if k=='terminal' else 'public',value,record['roles'][k])
    return row


def audit(folder=ROOT/'router-repair'):
    slots = list(study.allocation())
    records = v.read(folder.parent/'router-receipts.json')
    require({s['trial'] for s in slots}==set(records)=={p.stem for p in folder.glob('*.json')},
            'Incomplete repair matrix')
    seen = set()
    for slot in slots:
        name = slot['trial']
        data = v.read(folder/(name+'.json'))
        for call in data['calls']:
            uid = call['response']['id']
            require(uid not in seen,'Reused model response')
            seen.add(uid)
        yield verify(data,slot,records[name])


if __name__=='__main__':
    for row in audit():
        print(json.dumps({k:row[k] for k in ('trial','task','origin','tests','submitted','reward',
              'tokens','repair_opportunity_chain','grade_seconds')}))

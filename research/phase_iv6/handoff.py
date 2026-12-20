"""Controlled word transfers on every submitted single-target bridge in the original panel."""
from hashlib import sha256
from pathlib import Path

from research.phase_ii import transfer, challenge
from research.phase_iii.lineage import PRIOR, consumer
from research.phase_iii.challenges import observation
from .coverage import require

MODES = dict(gap=(0,0,0), wait=(1,0,0), pipelined=(0,1,0), both=(1,1,0), cancel=(1,0,1))


def material(contract,mode):
    body = Path(__file__).with_suffix('.sv').read_text()
    return transfer.bench([(contract['base'],contract['size']-4,*MODES[mode])],(32,32,1,1,1),body)


def cases(combined):
    contracts = {}
    for task,r in consumer.load(combined,PRIOR):
        if (task['family'] != 'finite_ahb_apb_v1' or task['activity'] != 'implementation'
                or r['cohort'] != 'primary'):
            continue
        name = task['task']
        c = transfer.contract(name,task['visible']['spec.md'])
        if name not in contracts:
            contracts[name] = c
            for label,alternate,fault in [('immediate',False,0),('registered',True,0),
                                           ('drops_command',False,8),('ignores_reset',False,7)]:
                yield c,name+'-'+label,label,transfer.generate.reference(c,alternate,fault),None
        require(c == contracts[name], 'Changed mapping')
        if r['submitted']:
            require(sha256(r['submission'].encode()).hexdigest()==r['source'],'Wrong artifact')
            yield c,r['trial'],'submission',r['submission'],r['reward']
    require(len(contracts)==22,'Incomplete contract set')


def run(combined,prefix):
    for c,key,label,src,reward in cases(combined):
        require(transfer.source_policy(src) is None, 'Unsupported candidate')
        results = {}
        cost = 0
        for name in MODES:
            r = challenge.simulate(prefix,material(c,name),src)
            cost += r['compile_s'] + r.get('simulation_s',0)
            results[name] = observation(r)
        yield dict(task=c['task_id'],case=key,control=label,source=sha256(src.encode()).hexdigest(),
                   original=reward,observations=results,seconds=cost)


def checked_control(label,mode,result):
    wanted = ('cancellation' if label=='ignores_reset' and mode=='cancel' else
              'early_read' if label=='drops_command' and mode in ('pipelined','both') else None)
    if wanted:
        require(result==dict(status='counterexample',index=0,check=wanted,expected='1',actual='0'),
                'Masked bridge fault')
    else:
        require(result==dict(status='pass',observations=1),'Unexpected control failure')


def check(rows,combined):
    from collections import Counter
    trials = [r for r in rows if r['control']=='submission']
    require(len(rows)==len({r['case'] for r in rows})==191 and
            Counter(r['original'] for r in trials)=={None:1,0:94,1:8},'Recheck frame')
    primary = rows[0]['task']
    paired = Counter()
    for r,(c,key,label,src,reward) in zip(rows,cases(combined),strict=True):
        require(r['source']==sha256(src.encode()).hexdigest() and
                (r['task'],r['control'],r['case'],r['original'])==(c['task_id'],label,key,reward)
                and set(r['observations'])==set(MODES),'Misbound historical bridge')
        needs = label=='submission' or primary==r['task']
        require(('industrial' in r)==needs,'Wrong VCS subset')
        if needs:
            proof = r['industrial']
            require(proof['bench']==sha256(material(c,'gap')[0].encode()).hexdigest() and
                    proof['source']==r['source'] and proof['compile']['exit']==0,'Compile drift')
        for k in MODES:
            obs = r['observations'][k]
            if label!='submission':
                checked_control(label,k,obs)
            if not needs:
                continue
            v = proof[k]
            require(v['vectors']==sha256(material(c,k)[1].encode()).hexdigest(),'Changed traffic')
            if v['exit']==124:
                require(label=='submission' and obs['status']=='simulation_timeout'
                        and v['observation']=={'status':'timeout'},'Unexpected timeout')
            else:
                require(v['exit']==0 and v['observation']['status'] in ('pass','counterexample'),
                        'Not an industrial result')
            if label!='submission':
                checked_control(label,k,v['observation'])
            else:
                paired[obs['status'],v['observation']['status']] += 1
            if obs['status'] in ('pass','counterexample'):
                require(obs==v['observation'],'Tool disagreement')
    return paired

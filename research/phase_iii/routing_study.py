"""Reconcile historical outcomes, supplemental pin tests and revised qualifications."""
from pathlib import Path
import re

from . import routing_gate as gate,exchange
from .routing_gate import ROOT, router,v,require


def history(records):
    expected = {}
    for mode,digest in gate.ANCHORS.items():
        plans,rows = gate._review(mode,digest)
        for r in rows:
            key,k = r['task'],r['case']
            if k in plans[key]['history']:
                expected.setdefault((key,k,r['source']),{})[mode] = r['vcs_result']
    require(len(records)==len(expected)==4,'Wrong size')
    for item in records:
        key = item['task'],item['original_trial'],item['source']
        require(key in expected and item['paired_checks']==expected.pop(key) and
                item['primary']==1 and item['suite_size']==27 and item['recomputed_conjunction']==0
                and re.fullmatch('[a-f0-9]{64}',item['primary_record']),'Historical drift')
    return plans


def identities():
    plans = history(v.read(ROOT/'router-recheck.json'))
    rows = {m:gate._review(m,h)[1] for m,h in gate.ANCHORS.items()}
    for key,p in sorted(plans.items()):
        banks = {}
        for m,h in gate.ANCHORS.items():
            digests = {r['bank'] for r in rows[m] if 'selection' in r and r['task']==key}
            require(len(digests)==1,'Different controls')
            banks[m] = dict(bank=digests.pop(),receipt=h)
        yield dict(task=key,profile='router-ownership-1',parent=p['package'],spec=p['revised'],
                   controls=banks,adapter=v.sha(Path(gate.__file__)),generator=v.sha(Path(router.__file__)),
                   parser=v.sha(Path(gate.challenge.__file__)))


def qualifications(items):
    bases = list(identities())
    require(len(items)==len(bases),'Not all maps graded')
    for base,item in zip(bases,items,strict=True):
        binding = item['binding']
        require(binding==dict(base,roles=binding['roles']) and
                set(binding['roles'])=={'public','terminal','heldout'} and
                len(set(binding['roles'].values()))==3,'Unbound capsule')
        for h in [*binding['roles'].values(),item['source'],item['seal'],item['receipt']]:
            require(re.fullmatch('[a-f0-9]{64}',h),'Bad identity')
        key = base['task']
        for m,h in gate.ANCHORS.items():
            rows = gate._review(m,h)[1]
            [ctrl] = [r for r in rows if r['case']==item['control'] and r['task']==key]
            require(item['control'] in router.half_reset.LEGAL and item['source']==ctrl['source']
                    and ctrl['vcs_result']==item['supplement'][m] and
                    ctrl['vcs_result']['status']=='pass','Unconfirmed control')
        require(set(item['supplement'])==set(gate.ANCHORS) and
                item['reward']==1 and item['primary_cases']==27 and item['seconds']>0
                and item['checked']>0 and item['aborted']>=0
                and item['planned']==item['checked']+item['aborted'],'Unbalanced activity')
    return {r['binding']['task']:v.api.digest(r['binding']) for r in items}


def allocation():
    tags = qualifications(v.read(ROOT/'router-qualification.json'))
    plans,rows = gate._review('cancel_w',gate.ANCHORS['cancel_w'])
    for i,key in enumerate(sorted(plans)):
        p = plans[key]
        if p['history']:
            [(parent,h)] = p['history'].items()
        else:
            parent = 'late_data'
            [h] = [r['source'] for r in rows if r['case']==parent and r['task']==key]
        k = dict(task=key,origin=parent,initial=h,spec=p['revised'],verifier=tags[key])
        yield dict(k,condition=v.api.digest(k),trial=f'guarded-repair-{i}',arm='repair',
                   feedback='category',limits=vars(v.Limits(2,False,seconds=2400,tool_seconds=1800)))


if __name__=='__main__':
    print('Reconciled amended contracts:',len(list(identities())))
    if (ROOT/'router-qualification.json').exists():
        print('Reconciled SDK qualifications:',len(list(allocation())))

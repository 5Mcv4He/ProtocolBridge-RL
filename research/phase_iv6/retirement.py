"""Re-enrol only source-matched X2P repairs and complete designs with fresh controls."""
from collections import defaultdict
from dataclasses import asdict

from research.cross_model_v1 import campaign
from research.phase_ii.intervention import Limits
from .coverage import ROOT, digest, require, read
from .renewal import LEGACY

CONTROLS = ROOT/'retirement-controls.jsonl'
PIN = 'b026988920ad86efab1ca761f44d2c6e4b91f27605e63fb91a27e00011d43bec'


def cases():
    require(digest(CONTROLS)==PIN,'Changed qualification')
    entries,_ = campaign.inventory(LEGACY)
    groups = defaultdict(list)
    for r in read(CONTROLS):
        groups[r['condition']].append(r)
    bindings = {x['condition']:x for x in read(ROOT/'bindings.jsonl')}
    require(len(groups)==13,'Incomplete X2P controls')
    tasks = {}
    for k,rows in groups.items():
        x = entries[k]
        bound = bindings[k]
        composed = x['family']=='routed_retirement_windows_v2'
        require(bound['bound'] and not bound['paused'] and bound['version']==x['gate']
                and (composed or x['start'] in ('restricted_repair','capsule_site'))
                and x['file']=='bridge.sv' and x['public_tests']==(2 if composed else 4)
                and [r['reward'] for r in rows]==[0,1] and rows[0]['source']!=rows[1]['source'],
                'Unqualified comparator')
        for r in rows:
            ok = r['reward']==1
            require(r['task']==x['task_id'] and r['gate']==x['gate'] and len(r['record'])==64
                    and r['seconds']>0 and r['runs']>0 and r['compiles']>0
                    and r['category']==('pass' if ok else 'protocol_timing_error' if composed
                                        else 'transaction_functional_error'),'Wrong control classification')
            if ok:
                require(r['cases']>0 and r['bins']>0 and r['checks']>0,'No functional coverage')
            if composed:
                require(r['goal']=='bad_target' and r['compiles']==1 and r['cases']==r['runs'],
                        'Missing routed schedules')
            else:
                require(r['goal']==x['goal'] and r['checks']>0 and (r['pin_errors']==0)==ok
                        and r['compiles']==1+ok and r['runs']==1+r['cases']
                        and (ok or r['source']==x['initial']),'Wrong repair witness')
        tasks[k] = x
    return tasks


def batches(tasks):
    keys = sorted(tasks,key=lambda k:tasks[k]['task_id'])
    for n,sequence in enumerate((keys,keys[::-1]),1):
        for i,k in enumerate(sequence):
            x = tasks[k]
            slot = dict(trial=f"site46-{n}-{x['task_id']}",condition=k,task=x['task_id'],
                        initial=x['initial'],spec=x['spec'],verifier=x.get('verification') or x['gate'],
                        kind=x['family'],origin=x['start'],arm='A',feedback='category',
                        bank=PIN,limits=asdict(Limits(x['public_tests'],False)))
            yield f'site-w{n}-{i:02d}',[slot]

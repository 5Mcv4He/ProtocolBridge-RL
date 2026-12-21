"""Receipt and sampling rules for fresh matched controls on generated bus tasks."""
from collections import Counter, defaultdict
from dataclasses import asdict
from research.cross_model_v1 import campaign
from research.phase_ii.intervention import Limits
from .coverage import ROOT, read, digest, require
from .renewal import LEGACY

PIN = '313c9761d35a22ab9d9c69795041a2cf4e65a2f96b7f254238a991f01c111c5f'
# Legal control, mutant, first functional symptom, number of completed legal schedules.
RULES = {
    'apb-register-contract-v1':('reference_state_output','bad_ignore_strobe','state_readback',{1}),
    'finite_ahb_apb_v1':('reference_registered','address_identity','address_translation',{5}),
    'ahb_router_v1':('reference_direct','wrong_target','target_selection',{8,11}),
}


def check(case,items):
    good,bad,cause,counts = RULES[case['family']]
    require(len(items)==2 and items[0]['inputs']==items[1]['inputs']
            and items[0]['source']!=items[1]['source'],'Unmatched controls')
    for i,row in enumerate(items):
        require(row['gate']==case['gate'] and case['task_id']==row['task']
                and row['family']==case['family'] and row['seconds']>0
                and row['control']==(bad if i else good)+'.sv'
                and row['reward']==1-i and row['cause']==(cause if i else None)
                and row['category']==('transaction_functional_error' if i else 'pass'),
                'Wrong fault or control')
        names = [log['stage'] for log in row['logs']]
        simulations = sum(n.startswith('sim') and n.endswith('.log') for n in names)
        require(all(len(log['sha'])==64 for log in row['logs'])
                and len(names)==len(set(names))==simulations+1 and 'compile.log' in names
                and simulations==row['simulations'] and simulations in ({1} if i else counts),
                'Incomplete control execution')


def cases():
    path = ROOT/'material-controls.jsonl'
    require(digest(path)==PIN,'Changed bus controls')
    pairs = defaultdict(list)
    for item in read(path):
        pairs[item['key']].append(item)
    entries,_ = campaign.inventory(LEGACY)
    roster = {k:v for k,v in entries.items() if v['kind']=='generated' and not v.get('alias')
              and v['family'] in RULES}
    require(set(roster)==set(pairs) and len(pairs)==46,'Incomplete roster')
    bound = {row['condition']:row for row in read(ROOT/'bindings.jsonl')}
    for key,case in roster.items():
        require(bound[key]['bound'] and not bound[key]['paused'] and case['public_tests']==2
                and case['gate']==bound[key]['version'],'Changed admission')
        check(case,pairs[key])
    return roster


def batches(roster):
    # A separate first position per family. The second pass reverses both the
    # family interleaving and the order of the task keys.
    groups = [[k for k in sorted(roster) if roster[k]['family']==f] for f in sorted(RULES)]
    order = [k for i in range(max(map(len,groups))) for group in groups for k in group[i:i+1]]
    for n,sequence in enumerate((order,order[::-1]),1):
        for i in range(0,len(sequence),3):
            slots = []
            for k in sequence[i:i+3]:
                x = roster[k]
                slots.append(dict(trial=f"material46-{n}-{x['task_id']}",condition=k,task=x['task_id'],
                                  initial=x['initial'],spec=x['spec'],verifier=x['gate'],
                                  kind=x['family'],origin=x['start'],arm='A',feedback='category',
                                  bank=PIN,limits=asdict(Limits(2,False))))
            yield f'material-w{n}-{i//3:02d}',slots


if __name__=='__main__':
    print(Counter(r['family'] for r in cases().values()))

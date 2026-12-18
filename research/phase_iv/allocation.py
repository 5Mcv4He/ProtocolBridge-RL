"""Compare prospective allocation rules using one common, randomized experiment.

Portfolio members overlap. Sample each selected condition once per intervention
and charge its observed cost to every rule which would have selected it.
"""
from collections import defaultdict
from functools import lru_cache
from random import Random

from . import budget,diagnosis,boundary
from .audio_suite import require,v

SEEDS = dict(stereo=78147,scan=78158,pixel=78160)
ARMS = dict(B='first_sample',C='first_and_preservation',E='first_and_localized_preservation')


@lru_cache(maxsize=3)
def select(label):
    history = defaultdict(list)
    for r,d in budget.records(label+'-budget'):
        if r['origin']!='design':
            history[r['condition']].append((r,d['slot']))
    options = {}
    for k,pair in history.items():
        require(len(pair)==2 and {r['arm'] for r,_ in pair}=={'T2','T4'},'Wrong historical pair')
        rows = [r for r,_ in pair]
        cost = sum(r['tokens'] for r in rows)
        require(cost>0,'Unknown expense')
        wins = sum(r['candidate'] for r in rows)
        options[k] = dict(slot=pair[0][1],tokens=cost,mixed=wins==1 and all(r['reward'] is not None for r in rows),
                          repairs=sum(r['repair'] for r in rows),failures=sum(r['reward']==0 for r in rows))
    rng = Random(SEEDS[label])
    choices = list(options)
    rng.shuffle(choices)
    # Round robin across distinct contracts, then distinct defects within contract.
    positions = {}
    counts = defaultdict(int)
    for k in choices:
        task = options[k]['slot']['task']
        positions[k] = counts[task]
        counts[task] += 1
    coverage = sorted(choices,key=positions.get)
    cheap = sorted(choices,key=lambda k:options[k]['tokens'])
    def frontier(k):
        z = options[k]
        return (-z['repairs'],-int(z['mixed']),-z['failures'])
    recovery = sorted(choices,key=frontier)
    return {k:dict(start=options[k]['slot'],policies=[rule for rule,ranking in
                [('coverage',coverage),('low_tokens',cheap),('recovery',recovery)] if k in ranking[:18]])
            for k in choices}


def allocation(label):
    chosen = [z for z in select(label).values() if z['policies']]
    require(all(sum(name in z['policies'] for z in chosen)==18 for name in
                ('coverage','low_tokens','recovery')),'Unequal panels')
    rng = Random(SEEDS[label]+1)
    rng.shuffle(chosen)
    for i,z in enumerate(chosen):
        if label=='pixel':
            z = dict(z,start=boundary.revised(z['start']))
        for arm in rng.sample(list(ARMS),3):
            yield dict(z['start'],arm=arm,trial=f'{label}-local-{i:03d}-{arm}',
                       feedback=ARMS[arm],policies=z['policies'],
                       limits=vars(v.Limits(4,False)),localization=label)


def location(slot,initial,text,prefix):
    """First changed-to-wrong publicly measured output, never an edit suggestion."""
    kind = slot['kind']
    bits,edge = diagnosis.bits,diagnosis.edge
    if kind=='stereo_mailbox':
        p = diagnosis.audio_suite.inventory()[slot['task']]
        original = bits.behavior(initial)^bits.goal(p)
        current = bits.behavior(text)^bits.goal(p)
        damage = current & ~original
        if not damage:
            return None
        flat = 0
        for i in range(3):
            flat |= (damage>>(i*bits.SIZE))&bits.ONES
        index = (flat&-flat).bit_length()-1
        _,rows = diagnosis.audio_suite.check.table(p,'public')
        return dict(domain='isolated public row',row=index,inputs=dict(zip(bits.c.INPUTS,rows[index][0])),
                    newly_wrong_outputs=[key for i,key in enumerate(bits.c.OUTPUTS)
                                         if damage>>(i*bits.SIZE+index)&1])
    suite,order,_,pins = edge.PROFILES[kind]
    p = suite.inventory()[slot['task']]
    before = edge.capture(kind,p,initial,prefix)
    after = edge.capture(kind,p,text,prefix)
    delta = edge.compare(before,after)
    if not delta['broken']:
        return None
    damage = after.wrong & ~before.wrong
    w = before.width
    i = ((damage&-damage).bit_length()-1)//w
    return dict(domain='public rising edge',edge=i,inputs=list(diagnosis.stimuli(kind,p)[i]),
                input_order=pins,output_order=order,
                newly_wrong_mask=format((damage>>(w*i))&((1<<w)-1),f'0{w}b'))


if __name__=='__main__':
    for label in SEEDS:
        batch = list(allocation(label))
        print(label,len(batch),len({s['task'] for s in batch}))

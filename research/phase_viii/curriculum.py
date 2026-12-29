"""Change exposure to rule notation or the size of the required deliverable."""
from collections import defaultdict
import re
from random import Random

from research.phase_vi.assets import pin, require
from research.phase_vii.generalization import handoff_frame, pins
from . import tasks, oracle


def mixed():
    varied = tasks.diversity()['varied']
    groups = defaultdict(list)
    for i,row in enumerate(varied):
        lines = row['prompt'].splitlines()
        groups[row['mask'], lines[0].split()[1] == lines[2].split(':')[0]].append(i)
    require(len(groups) == 8 and all(len(indices) == 8 for indices in groups.values()), 'Layout skew')
    rng = Random(912)
    convert = {i for indices in groups.values() for i in rng.sample(indices,4)}
    rows = []
    for i,row in enumerate(varied):
        lines = row['prompt'].splitlines()
        if i in convert:
            lines[2:4] = [tasks.instruction(*oracle.rule(s), 'rows') for s in lines[2:4]]
        rows.append(dict(row, prompt='\n'.join(lines)))
    return dict(mixed=rows)


def framed(mode, check=False):
    require(mode in ('context','full'), 'Unknown contract')
    arms = dict(unique=tasks.training()['unique'],varied=tasks.diversity()['varied'])
    out, controls = {}, []
    for arm, rows in arms.items():
        out[arm] = []
        for i, r in enumerate(rows):
            lines = r['prompt'].splitlines()
            names = list(oracle.expressions(r['answer']))
            rules = dict(oracle.rule(line) for line in lines[2:4])
            fields = [sorted(set(re.findall(oracle.IDENT, ' '.join(rules[n])))) for n in names]
            inputs = fields[0]+fields[1]
            require(len(set(inputs)) == 8, 'Training signal alias')
            start = handoff_frame.frame(names, inputs, '\n'.join(lines[:2]))
            label = handoff_frame.frame(names, inputs, r['answer'])
            prompt = tasks.prompt(start, names, lines[2:4], False, mode)
            out[arm].append(dict(group=r['group'], mask=r['mask'], prompt=prompt,
                                 starter=pin(start), answer=label if mode=='full' else r['answer']))
            if check:
                events = [(rst, x*256+53) for x in range(256) for rst in (1,0)]
                a,b = [oracle.expected(signals, rules[n]) for signals,n in zip(fields,names)]
                truth = [v for i in range(256) for v in (0, a[i%16]*256 + b[i//16]*53)]
                observed = pins.simulate(label, events)[0]
                bad = pins.simulate(start, events)[0]
                mask = sum(1 << j for j,bits in enumerate((0xff00,0xff))
                           if any((x^y) & bits for x,y in zip(observed,bad,strict=True)))
                require(truth==observed and mask==r['mask'], 'Frame mismatch')
                controls.append(dict(arm=arm, index=i, mask=mask, observed=pin(str(truth)),
                                     initial=pin(str(bad))))
    return out,controls

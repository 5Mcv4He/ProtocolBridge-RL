"""Check the four matched starts, replay deliveries, then derive independent outcomes."""
from collections import Counter
from dataclasses import asdict
from pathlib import Path
import json

from research.phase_ii import trim, probes
from .exchange import replay, v, require
from .feedback import POLICIES, alarm

ROOT = Path('experiments/phase-iii/fifo')


def verify(data):
    row = replay(data)
    checked = list(probes.tested(data))
    require(len(checked)==row['tests'] and all(s['agree'] for s in checked),
            'Public decision differs from finite model')
    if not row['submitted']:
        return dict(row, outcome='unsubmitted', prefix=None)
    doc = data['submission']
    k, value = probes.predict(data['initial'], doc)
    receipt = data['terminal']
    require(receipt['reward']==value, 'Terminal decision differs from finite model')
    if k=='invalid':
        return dict(row, outcome=k, prefix=None)
    seq = json.loads(doc)
    require(receipt['verification_complete'] and receipt['checked']==6*len(seq)
            and receipt['compile_exit']==receipt['simulation_exit']==0, 'Missing activity')
    alert = alarm(seq, 5)
    start = json.loads(data['initial']['tests.json'])
    pos, _, _ = alarm(start, 5)
    return dict(row, outcome=alert[2] if alert else k, length=len(seq),
                prefix=seq[:pos-1]==start[:pos-1], first_alarm=alert and alert[0])


def review(root=ROOT):
    rows, ids = [], set()
    items = list(trim.inventory())
    require(len(items)==len({r['initial'] for r,_ in items})==4,'Unmatched starts')
    require({p.stem for p in root.glob('*.json')}==
            {f'fifo-{i}-{j}' for i in range(3) for j in range(4)}, 'Wrong trial set')
    for i in range(3):
        for j,(r,files) in enumerate(items):
            trial = f'fifo-{i}-{j}'
            d = v.read(root/(trial+'.json'))
            require(d['initial']==files and d['slot']==dict(trial=trial, arm='A',
                    condition=r['condition'], task=trim.TASK, spec=r['spec'],
                    origin=r['parent_trial'], initial=r['initial'], feedback=POLICIES[(i+j)%3],
                    limits=asdict(v.arm(4,'A'))), 'Unplanned treatment')
            for call in d['calls']:
                key = call['response']['id']
                require(key not in ids, 'Reused request')
                ids.add(key)
            rows.append(verify(d))
    return rows


def summary(rows):
    return dict(starts=len(rows), outcomes=dict(Counter(r['outcome'] for r in rows)),
                prefix=sum(r['prefix'] is True for r in rows),
                **{k:round(sum(r[k] for r in rows),3) for k in
                   ('tokens','cache_tokens','requests','tests','seconds','grade_seconds',
                    'repair_opportunity_chain','submitted_untested','submitted')})


if __name__=='__main__':
    rows = review()
    for policy in POLICIES:
        print(policy,summary([r for r in rows if r['feedback']==policy]))
    print('all',summary(rows))

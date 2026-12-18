"""Audit minimum separating sequences, the complete waveform and the public subset."""
import argparse
from collections import Counter
from pathlib import Path
import json

from . import wave_study as wave, wave_policy
from .exchange import require, v, fingerprint, replay
from .wave_study import catalog, session, model, ROOT


def evidence(case,seq):
    words = []
    states = model.initial(case.devices)[0]
    histories = [[],[],[]]
    for node,outputs in model.trace(case.devices,seq):
        bits = []
        for i,(s,o) in enumerate(zip(states,outputs)):
            bits.extend(s+o)
            histories[i].append(o)
        words.append(''.join(map(str,bits)))
        states = node[0]
    return fingerprint('\n'.join(words)),len(set(map(tuple,histories)))


def check(records,simulate=False,prefix=None):
    jobs = [(c,k,text,role) for c in wave.inventory().values() for k,text in session.probes(c)
            for role in ('public','terminal','heldout')]
    require(len(records)==len(jobs),'Unexpected control count')
    if simulate:
        fresh = iter(wave.controls(prefix))
    for (c,label,text,role),r in zip(jobs,records):
        seq = c.parse(text.encode())
        cause = dict(invalid=None,positive='pass',prefix='collision',long='long')[label]
        require(r['task_id']==c.name and r['label']==label and r['evaluation_role']==role
                and r['source_sha256']==fingerprint(text) and r['method']=='lin-sequence-v1'
                and r['verifier']==v.api.digest(session.identity(c))
                and r['reward']==(None if cause is None else int(cause=='pass'))
                and r['category']==('invalid_submission' if not seq else 'pass' if label=='positive'
                                    else 'insufficient_detection')
                and r['verification_complete']==bool(seq),'Wrong qualification')
        if seq:
            digest,distinct = evidence(c,seq)
            bench = session.sim.top(c,seq,role)[0]
            z = r['observation']
            require(z['cause']==cause==c.objective(seq) and z['bench']==fingerprint(bench)
                    and z['steps']==r['checked']==len(seq) and z['distinct']==distinct
                    and z['dump']==r['evidence_sha256']==digest
                    and min(z['compile_s'],z['simulation_s'])>0,'Wrong waveform')
        else:
            require('observation' not in r and 'checked' not in r,'Unexpected activity')
        if simulate:
            require(catalog.verify.stable(next(fresh))==catalog.verify.stable(r),
                    'Fresh VCD result changed')
    return dict(decisions=len(records),simulations=sum('observation' in r for r in records))


def verify(data,case,language):
    row = replay(data)
    text = case.start()
    require(data['initial']=={'spec.md':case.spec(),'events.json':text},'Different task or start')
    tested = []
    delivered = 0
    def judge(text,receipt):
        seq = case.parse(text.encode())
        cause = case.objective(seq) if seq else 'invalid'
        if seq:
            require((tuple(seq) in language)==(cause=='pass'),'Search disagreement')
            require(receipt['checked']==len(seq) and
                    receipt['evidence_sha256']==evidence(case,seq)[0],'Waveform digest drift')
        require(receipt['reward']==(int(cause=='pass') if seq else None)
                and receipt['verification_complete']==bool(seq),'Inconsistent score')
        return cause

    for step in data['trace']:
        if not step['executed']:
            continue
        a,z = step['action'],step['observation']
        if a['tool']=='edit':
            text = a['content']
        if a['tool']=='test':
            cause = judge(text,data['public'][f"public-{step['action_index']:02d}"])
            require(z['status']=={'pass':'PASS','collision':'FAIL','long':'FAIL',
                                  'invalid':'INVALID'}[cause],'Public disagreement')
            tested.append(cause)
            delivered += int('samples' in z and step['observation_delivered'])
    final = judge(text,data['terminal']) if row['submitted'] else 'unsubmitted'
    return dict(row,outcome=final,minimum=len(language[0]),alternatives=len(language),
                wave_events=delivered,invalid_tests=tested.count('invalid'),
                lost_separation=int('long' in tested and final=='collision'))


def audit(root):
    jobs = list(wave.allocation())
    accepted = {members[0].name:(members[0],words) for words,members in catalog.unique()}
    require({p.stem for p in root.glob('*.json')}=={s['trial'] for s in jobs},'Cohort mismatch')
    seen = set()
    for s in jobs:
        data = v.read(root/(s['trial']+'.json'))
        require(data['slot']==s,'Unexpected condition')
        for item in data['calls']:
            key = item['response']['id']
            require(key not in seen,'Call reuse')
            seen.add(key)
        yield verify(data,*accepted[s['task']])


def compare(rows):
    plan = wave_policy.orders()
    result = dict(ranking=v.api.digest(plan),selections=wave_policy.measure(rows,plan))
    grouped = {}
    for a in 'ACW':
        group = [r for r in rows if r['arm']==a]
        grouped[a] = {r['task']:r['reward']==1 for r in group}
        stats = {k:round(sum(r[k] for r in group),3) for k in (
            'starts','requests','tokens','cache_tokens','seconds','grade_seconds','wave_events',
            'invalid_tests','tests','repair_opportunity_chain','lost_separation','submitted_untested')}
        result[a] = dict(stats,outcomes=Counter(r['outcome'] for r in group),
                         depth=Counter(r['minimum'] for r in group if r['reward']==1),
                         kind=Counter(r['kind'] for r in group if r['reward']==1))
    for a,b in ('AC','CW','AW'):
        result[a+b] = Counter(grouped[b][k]-grouped[a][k] for k in grouped[a])
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--prefix',type=Path)
    opt = parser.parse_args()
    records = [json.loads(line) for line in (ROOT/'wave-controls.jsonl').read_text().splitlines()]
    print(check(records,opt.simulate,opt.prefix))
    folder = ROOT/'wave-study'
    if folder.exists():
        print(json.dumps(compare(list(audit(folder))),indent=2))

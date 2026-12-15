"""Build a repair starter from an executed diagnostic failure, never a reserved result."""
import argparse
from pathlib import Path
import json

from research.activity_v1 import STUDY, read, require, sha, load_training
from task_families.diagnostics_v1.generate import material
from task_families.diagnostics_v1.objects import parse, predict, controls, LEGAL
from task_families.diagnostics_v1.oracle import score


def build(trial, action, out):
    row, = [r for r in read(STUDY/'D/results.json')['rows'] if r['trial_id']==trial]
    directory=STUDY/'D/exchange'/trial
    episode,=load_training(directory/'manifest.json',row['manifest_sha256'])
    events=[e for e in episode['tool_events'] if e['executed'] and e['action']['tool'] in ('test','submit')]
    event, = [e for e in events if e['action_index']==action]
    job, = [r for e,r in zip(events,row['grade_audit'],strict=True) if e==event]
    submitted=event['action']['tool']=='submit'
    role='terminal' if submitted else 'public'
    require(job['evaluation_role']==role and job['verification_complete'] and job['reward']==0
            and job['category']=='insufficient_detection' and job['compile_exit']==job['simulation_exit']==0
            and (episode['outcome'] if submitted else event['observation'])['category']==job['category'],
            'Requires a witnessed functional failure')
    meta,files,_,plan=material(row['base_task_id'],row['arm'])
    digest=event['observation']['source_sha256']
    raw=directory/'artifacts'/(digest+('.json' if submitted else '.txt'))
    require(digest==job['source_sha256']==sha(raw) and episode['task_id']==meta['task_id'],
            'Changed source or condition')
    c=plan['contract']
    rows=parse(c,raw.read_bytes())
    verdict=score(c,job['goal'],rows,[predict(c,rows,k) for k in LEGAL+controls(c)])
    require(all(job[k]==v for k,v in verdict.items()),'Changed witness')
    work=out/'workspace'
    out.mkdir(parents=True)
    work.mkdir()
    (work/'tests.json').write_bytes(raw.read_bytes())
    text=files['spec.md'].replace('Replace only','Repair the supplied failing sequence. Replace only')
    (work/'spec.md').write_text(text)
    receipt=dict(base=meta['base_task_id'],parent=meta['task_id'],gate=meta['gate_sha256'],
                 starter=digest,source='observed_model_failure',trial=trial,action=action,role=role,
                 spec=sha(work/'spec.md'),evidence=job['evidence_sha256'],manifest=row['manifest_sha256'],
                 status='starter_only_requires_new_consumption_plan')
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('trial')
    p.add_argument('action',type=int)
    p.add_argument('out',type=Path)
    print(json.dumps(build(**vars(p.parse_args()))))

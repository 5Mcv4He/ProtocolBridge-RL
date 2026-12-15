"""Rebuild the three pilot outcomes without a model, private inputs or EDA."""
from pathlib import Path
from collections import Counter
import json

from .exchange import analyze
from .episode import read,sha
from .transport import require
from .registry import INVENTORY
from . import repair

HOME = Path('experiments/cross-model-v1')


def verify():
    old = read(INVENTORY)
    controls = read(HOME/'repair-controls.json')
    plan = read(HOME/'repair-plan.json')
    require(sha(HOME/'repair-plan.json')==controls['plan'] and plan['source']==sha(repair.__file__),
            'Changed production evidence')
    rows = []
    for key in ('compat','swd','order'):
        entry = read(HOME/'training'/(key+'.json'))
        rows.append(analyze(entry))
        if key=='compat':
            event = entry['trace'][2]
            require(event['executed'] and event['action']['tool']=='edit'
                    and entry['trace'][3]['observation_delivered']
                    and entry['trace'][3]['observation']['category']=='invalid_submission','Missing feedback')
            draft = event['action']['content'].encode()
            meta,spec,raw = repair.derive(draft)
            require(meta==plan['meta'] and event['observation']['source_sha256']==meta['initial'],'Unbound origin')
        if key=='order':
            require(entry['initial']=={'spec.md':spec.decode(),'tests.json':raw.decode()}
                    and entry['task']['task_id']==meta['task_id'],'Changed derived start')
    require(rows==read(HOME/'results.json'),'Wrong aggregate')
    for case in plan['controls']:
        grade = controls['results'][case['case']]
        require(case['source']==grade['source_sha256'] and case['reward']==grade['reward'],'Wrong control')
    require(len({c['evidence_sha256'] for c in controls['results'].values() if 'evidence_sha256' in c})==5,
            'Repeated control archive')
    study = dict(schema='direct-function-pilot-v1',base_inventory=str(INVENTORY),base_sha256=sha(INVENTORY),
                 records=old['records']+len(rows),available_tool_trajectories=old['available_tool_trajectories']+len(rows),
                 new_model_trials=len(rows),new_complete_exchange_records=len(rows),primary_trials=0,
                 totals={k:sum(r[k] for r in rows) for k in ('reported_tokens','prompt_tokens','completion_tokens',
                         'prompt_cache_hit_tokens','seconds','requests','actions','tests','submitted')},
                 result_counts=dict(Counter(r['category'] for r in rows)),
                 direct_projection={f.name:sha(f) for f in sorted((HOME/'training').glob('*.json'))},
                 exact_snapshots=False)
    return study


if __name__=='__main__':
    result = verify()
    require(read(HOME/'inventory.json')==result,'Inventory mismatch')
    print(json.dumps(result['totals'],indent=2))

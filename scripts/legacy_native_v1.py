"""Historical X2P delivery qualification only. Never awards an RTL result."""
import json
from hashlib import sha256
from pathlib import Path

from environment.frozen_eda_job_v1 import sha
from scripts.legacy_material_v1 import ROOT, SOURCE, recover
from task_families.repair_conditions_v2 import require

FROZEN=ROOT/'experiments/activity-v1/legacy.json'


def prepare(key,folder,capsule=None):
    """Recover from frozen sources and build a deterministic no-inference SDK probe."""
    row,=[x for x in json.loads(SOURCE.read_text())['checks'] if x['task_id']==key]
    previous,=[x for x in json.loads(FROZEN.read_text())['jobs'] if x['task_id']==key]
    work=folder/'work'
    receipt=recover(row,work,capsule)
    require(receipt==previous,'Different restored material')
    edited=(work/'bridge.sv').read_text()+'\n// transport check only\n'
    actions=[('read',dict(file=f)) for f in ('spec.md','bridge.sv')]
    actions+=[('edit',dict(file='reference.sv',content='blocked')),
              ('edit',dict(file='bridge.sv',content=edited)),
              ('submit',{}),('edit',dict(file='bridge.sv',content='late'))]
    calls=[dict(type='tool-call',id='m-'+str(i),name=name,arguments=json.dumps(body))
           for i,(name,body) in enumerate(actions)]
    return dict(probe_only=True,api_key='zero-api-mechanism',filename='bridge.sv',
                mechanism_calls=calls,max_model_requests=20)


def check(key,folder):
    previous,=[x for x in json.loads(FROZEN.read_text())['jobs'] if x['task_id']==key]
    calls=json.loads((folder/'session/native-calls.json').read_text())
    events=json.loads((folder/'events.json').read_text())
    probe,=[e['checks'] for e in events if e['kind']=='isolation_probe']
    result,=[e['result'] for e in events if e['kind']=='mechanism_result']
    require(probe['uid']==1101 and probe['pid']==1 and probe['no_new_privs']=='1' and int(probe['cap_eff'],16)==0
            and all(v for k,v in probe.items() if k.endswith(('_absent','_denied')))
            and events[-1]['kind']=='stopped' and not any(e['kind']=='model_request' for e in events)
            and result['concluded'] is True and len(result['results'])==6,'Incomplete installed SDK probe')
    require([x['observation'].get('status') for x in calls]==
            [None,None,'REJECTED','EDITED','SUBMITTED','REJECTED'],'Incorrect action boundary')
    for call,file in zip(calls,('spec.md','bridge.sv')):
        obs=call['observation']
        require(obs['file']==file and sha256(obs['content'].encode()).hexdigest()==previous['workspace'][file],
                'Historical read differs')
    h=sha256((calls[1]['observation']['content']+'\n// transport check only\n').encode()).hexdigest()
    require(h==calls[3]['observation']['source_sha256']==calls[4]['observation']['source_sha256']
            ==sha(folder/'session/submission/bridge.sv')==sha(folder/'work/bridge.sv')
            and not (folder/'work/reference.sv').exists(),'Wrong frozen submission')
    return dict(task_id=key,workspace=previous['workspace'],edited_and_frozen=h,
                transport_calls=len(calls),events_sha256=sha(folder/'events.json'),
                calls_sha256=sha(folder/'session/native-calls.json'),model_requests=0,
                functional_requalification=False,native_rollout_admitted=False)

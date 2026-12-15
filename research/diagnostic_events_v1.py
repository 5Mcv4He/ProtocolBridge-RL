"""Explain only actually tested or submitted stimuli. No reserved inputs or counterfactual edits."""
from pathlib import Path
import json
from research.trajectory_uses import load_training,sha
from research.activity_v1 import STUDY,read,require
from task_families.diagnostics_v1.objects import parse,predict,controls,LEGAL
from task_families.diagnostics_v1.oracle import score
from environment.diagnostic_input_v1 import hint


def explain():
    rows=[]
    objects=read(STUDY/'selection.json')['objects']
    for r in read(STUDY/'D/results.json')['rows']:
        c=objects[r['base_task_id']]
        root=STUDY/'D/exchange'/r['trial_id']
        row,=load_training(root/'manifest.json',r['manifest_sha256'])
        events=[e for e in row['tool_events'] if e['executed'] and e['action']['tool'] in ('test','submit')]
        for event,j in zip(events,r['grade_audit'],strict=True):
            submit=event['action']['tool']=='submit'
            digest=j['source_sha256']
            artifact=root/'artifacts'/(digest+('.json' if submit else '.txt'))
            require(sha(artifact)==digest==event['observation']['source_sha256'],'Mismatch')
            out=dict(trial=r['trial_id'],action=event['action_index'],role=j['evaluation_role'],
                     digest=digest,category=j['category'])
            rows.append(out)
            if j['category']=='invalid_submission':
                if not submit:
                    out['offline_hint']=hint(c,artifact.read_bytes(),j)
                continue
            sequence=parse(c,artifact.read_bytes())
            faults=controls(c)
            traces=[predict(c,sequence,k) for k in LEGAL+faults]
            verdict=score(c,j['goal'],sequence,traces)
            require(all(j[k]==v for k,v in verdict.items()),'Published result disagrees with functional model')
            groups={}
            for key,trace in zip(('correct',)+faults,traces[1:]):
                groups.setdefault(trace,[]).append(key)
            out.update(length=len(sequence),same_observations=list(groups.values()))
            if 'depth' in c:
                legal=traces[0]
                out['first_error_on_legal_checker']=next((i for i,b in enumerate(legal,1) if b),None)
                out['full_exchange_first_difference']=next((i for i,(a,b) in enumerate(zip(legal,traces[2]),1) if a!=b),None)
    return dict(scope='Offline explanation of recorded results only. No hint or partition sent to solver.',events=rows)


if __name__=='__main__':
    print(json.dumps(explain(),indent=2))

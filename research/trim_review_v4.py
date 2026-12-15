"""Audit only observations from executed public tests. No hidden defect data."""
import json
from pathlib import Path
import sys

from task_families.probe_reduction_v1 import observed, task
from task_families.probe_reduction_v1.task import sha, require, read
from task_families.diagnostics_v3.pool import HOME as PREVIOUS


def review(private, group):
    home = PREVIOUS.parent/'activity-v4'/group
    rows = []
    for item in read(home/'results.json')['rows']:
        eid = item['trial_id']
        root = private/group/'runs'/eid
        plan = read(root/'freeze.json')
        engine = observed if plan['runtime']==observed.RUNNER else task
        g = engine.bind(plan)
        require(engine.check(root)['accepted'],'Replay failed')
        events = read(root/'session/trace.json')
        for test in item['tests']:
            idx = test['action']
            path = root/'session'/f'public-{idx:02}'
            event, = [e for e in events if e['action_index']==idx]
            obs = event['observation']
            h = test['sha256']
            require(event['executed'] and event['action']['tool']=='test' and obs['source_sha256']==h
                    and obs['status']==test['status'], 'Incorrect event')
            result = engine.replay(g,path,'public',h)
            data = observed.observe(g,(path/'candidate.json').read_bytes(),result)
            extra = engine is observed and obs['status']!='PASS'
            require(obs.get('input_check')==(data if extra else None),'Wrong diagnostic')
            rows.append(dict(trial=eid,action=idx,file=h,status=test['status'],details=data,
                             feedback_sent=extra and test['received']))
    return dict(reviewer=sha(__file__),observer=sha(observed.__file__),results=sha(home/'results.json'),rows=rows)


if __name__=='__main__':
    print(json.dumps(review(Path(sys.argv[1]),sys.argv[2]),indent=2))

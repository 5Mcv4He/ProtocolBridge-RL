"""Replay each rejected public test and project only the permitted feedback."""
import json
from pathlib import Path
import sys

from task_families.io_timing_v1 import task, feedback
from task_families.io_timing_v1.task import HOME, require, read, sha


def records(private,group):
    rows = []
    for item in read(HOME/group/'results.json')['rows']:
        eid = item['trial_id']
        root = private/group/'runs'/eid
        z = read(root/'freeze.json')
        m = feedback if z['runtime']==feedback.RUNNER else task
        require(m.check(root)['accepted'],'Unverified session')
        grader = m.bind(z)
        trace = read(root/'session/trace.json')
        for test in item['tests']:
            path = root/'session'/('public-%02d'%test['action'])
            event, = [x for x in trace if x['action_index']==test['action']]
            obs = event['observation']
            require(event['executed'] and event['action']['tool']=='test'
                    and obs['source_sha256']==test['sha256'] and obs['status']==test['status'],'Wrong event')
            r = m.replay(grader,path,'public',test['sha256'])
            hint = None
            if test['status']!='PASS':
                hint = feedback.diagnostic(None,task.GOAL,(path/'candidate.json').read_bytes(),r)
            require(obs.get('input_check')==(hint if m is feedback else None),'Different fields observed')
            rows.append(dict(trial=eid,action=test['action'],source=test['sha256'],details=hint,
                             delivered=m is feedback and bool(hint) and test['received']))
    return dict(observer=sha(feedback.__file__),reviewer=sha(__file__),results=sha(HOME/group/'results.json'),rows=rows)


if __name__=='__main__':
    print(json.dumps(records(Path(sys.argv[1]),sys.argv[2]),indent=2))

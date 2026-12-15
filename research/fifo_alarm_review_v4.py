"""Check every disclosed alarm against actual public VCS samples before any new sampling."""
from pathlib import Path
import argparse
import json

from task_families.fifo_extension_v1 import observed, task
from task_families.diagnostics_v3.pool import HOME as PREVIOUS, require, read, sha

HOME = PREVIOUS.parent/'activity-v4'


def report(private, group='M'):
    records = []
    for item in read(HOME/group/'results.json')['rows']:
        eid = item['trial_id']
        root = private/group/'runs'/eid
        freeze = read(root/'freeze.json')
        engine = observed if freeze['runtime']==observed.RUNNER else task
        require(sha(root/'freeze.json')==read(root/'result.json')['plan_sha256']
                and engine.check(root)['accepted'],'Broken session')
        g = engine.bind(freeze)
        tests = [x for x in read(root/'session/trace.json') if x['executed'] and x['action']['tool']=='test']
        require(len(tests)==len(item['tests']),'Missing calls')
        for x,t in zip(tests,item['tests']):
            h = t['sha256']
            obs = x['observation']
            folder = root/'session'/('public-%02d'%t['action'])
            result = engine.replay(g,folder,'public',h)
            require(h==obs['source_sha256'] and t['status']==obs['status'],'Wrong action')
            if t['status']!='FAIL':
                require('input_check' not in obs,'Unexpected feedback')
                continue
            raw = (folder/'candidate.json').read_bytes()
            message = observed.alarms(g.c,g.goal,raw,result)
            lines = (folder/'evidence/grade/simulation.log').read_text().splitlines()
            traces = ['']*6
            for row in lines:
                if row.startswith('PB_OBS '):
                    _,cycle,dev,bit = row.split()
                    i = int(dev)
                    require(len(traces[i])==int(cycle) and int(bit,16) in (0,1),'Invalid pin sample')
                    traces[i] += str(int(bit,16))
            require(traces[0]==traces[1] and traces[1:]==message['traces'],'Unmeasured alarms')
            require(obs.get('input_check')==(message if engine is observed else None),
                    'Profile mismatch')
            records.append(dict(trial=eid,action=t['action'],file=h,pin_archive=result['evidence_sha256'],
                                signatures=len(set(traces)),length=len(traces[0]),minimum_met=len(traces[0])==g.limit,
                                feedback_sent=engine is observed and t['received'],signals=message['traces']))
    return dict(observer=sha(observed.__file__),reviewer=sha(__file__),results=sha(HOME/group/'results.json'),
                scope='Only public functional failures. Reconstructed traces do not imply delivery.',rows=records)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('private',type=Path)
    parser.add_argument('group',default='M',nargs='?')
    opts=parser.parse_args()
    print(json.dumps(report(opts.private,opts.group),indent=2))

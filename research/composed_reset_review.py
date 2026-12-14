"""Forensic record of A4's missing response/reset intersections.

A successful review here never authorizes exchange, admission or a new reward.
The original v12 replay must remain rejected. No model or EDA is invoked.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from environment.native_tools.audit import audit
from research.evaluation_inventory import read
from research.trajectory_uses import sha
from scripts.check_composed_replay import check
from scripts.composed_grade_audit import audit as audit_grade
from scripts.package_costs import grade_cost


def require(condition, message):
    if not condition:
        raise ValueError(message)


def missing_response_bins(r):
    wanted = {f'x_reset_t{t}_s{s}' for t in range(3) for s in (7,8)}
    cross = r['functional_cross']
    require(r['reward'] is None and not r['verification_complete']
            and r['category']=='infrastructure_error' and not r['verdict_determinate']
            and r['reason']=='Required queue stimulus/coverage was not observed',
            'Not a coverage-limited verdict')
    require(cross['required']==66 and cross['observed']==60 and sorted(wanted)==cross['missing'],
            'Not the observed response/reset gap')
    witnesses = []
    for target in range(3):
        for stage in (7,8):
            case, = [c for c in r['cases'] if c['name']==f'target_reset_t{target}_s{stage}']
            reset, = case['reset_observations']
            require(reset['stage']==stage and reset['apb_completed']==1 and
                    all(reset[channel]==2 for channel in ('aw','w','ar')), 'Unwitnessed reset')
            witnesses.append(dict(target=target, response='B' if stage==7 else 'R',
                                  apb_completed=reset['apb_completed'],canceled=reset['canceled']))
    return witnesses


# Recompute observations from the actual logs with the package's own interpreter.
# Do not substitute a passing label for the aggregate coverage shortfall.
REPLAY = """
from pathlib import Path
import json,sys
from verifier.task003.campaign import interpret,REQUIRED_BINS
p=Path(sys.argv[1])
r=json.loads((p/'result.json').read_text())
cases=json.loads((p/'cases.json').read_text())
if len(cases)!=len(r['cases']) or not cases:raise ValueError('Incomplete run')
seen=set()
for c,s in zip(cases,r['cases']):
    folder=p/c['name']
    raw=interpret((folder/'simulation.log').read_text(),s['simulation_exit'],c)
    if s['name']!=c['name'] or raw['reward']!=1 or any(s.get(k)!=v for k,v in raw.items()):
        raise ValueError('Case mismatch')
    seen.update(raw['coverage_bins'])
for k in ('planned','checked','aborted'):
    if r[k]!=sum(x['scoreboard'][k] for x in r['cases']):raise ValueError('Bad ledger')
if r['planned']!=r['checked']+r['aborted']:raise ValueError('Incomplete ledger')
x=r['functional_cross']
if (sorted(REQUIRED_BINS-seen)!=x['missing'] or len(REQUIRED_BINS)!=x['required']
    or len(REQUIRED_BINS & seen)!=x['observed']):raise ValueError('Bad coverage summary')
print(len(cases))
"""


def review(trial):
    frozen = trial/'freeze.json'
    design = read(frozen)
    entry, = design['trials']
    package = Path(read(entry['admission'])['package'])
    require(entry['trial_id']=='census-a-07' and sha(frozen)==read(
        'experiments/rollout-calibration-v1/A4-plan.json')['plan_sha256'],'Not the frozen study')
    try:
        check(trial)
    except ValueError as err:
        if str(err)!='Frozen verdict replay failed':
            raise
    else:
        raise ValueError('Unexpected original replay result')
    session = trial/'session'
    r = read(trial/'result.json')
    calls = read(session/'native-calls.json')
    requests = read(session/'native-requests.json')
    events = read(trial/'events.json')
    sdk = audit(events,calls,requests,r['submitted'])
    require(sdk==read(trial/'audit.json') and sdk['accepted'] and r['solver_stop_confirmed'],
            'SDK audit differs')
    model_ms = 0
    steps = {}
    for event in events:
        e = event.get('notification',{}).get('payload',{}).get('event',{})
        if e.get('type') in ('step/start','assistant/message'):
            k = (e['data']['turn'],e['data']['step'])
            if e['type']=='step/start':
                steps[k] = e['time']
            else:
                model_ms += e['time']-steps.pop(k)
    public = []
    for i in (5,7):
        folder = session/f'public-{i:02d}'
        h = sha(session/f'candidate-{i-1:02d}.sv')
        grade = audit_grade(package,folder,design['config'],read(entry['inputs']['public']),'public',h)
        require(grade['reward']==1 and calls[i-1]['model_receipt_confirmed'],'No confirmed pass')
        public.append(dict(action=i,source_sha256=h,simulations=grade['simulation_records'],
                           received=True,verdict='PASS',cost=grade_cost(folder)))
    final = sha(session/'submission/bridge.sv')
    require(final==public[-1]['source_sha256']!=public[0]['source_sha256'],'Candidate mismatch')
    term = session/'terminal'
    grade = read(term/'result.json')
    witnesses = missing_response_bins(grade)
    require(grade['source_sha256']==final and sha(term/'bridge.sv')==final,'Submission drift')
    env = {k:os.environ[k] for k in ('PATH','HOME','LANG') if k in os.environ}
    count = int(subprocess.check_output([sys.executable,'-c',REPLAY,str(term.resolve())],
                                        cwd=package,env=env,timeout=60))
    return dict(schema='composed-reset-review-v1',scope='Research only. Not a training exchange or a new grade.',
                trial_id=entry['trial_id'], task_id=entry['task_id'], plan_sha256=sha(frozen),
                result_sha256=sha(trial/'result.json'), terminal_sha256=sha(term/'result.json'),
                scorer_sha256=sha(package/'verifier/task003/scoreboard.sv'),
                review_sha256=sha(__file__), protocol_replay_accepted=False, sdk_audit=sdk['accepted'],
                training_exported=False, submitted=r['submitted'], final_sha256=final,
                raw_reward=grade['reward'], category=grade['category'], coverage=grade['functional_cross'],
                ledger={k:grade[k] for k in ('planned','checked','aborted')}, terminal_cases=count,
                witnesses=witnesses, public=public, terminal_cost=grade_cost(term),
                actions=r['actions'], replies=sdk['model_responses'], tokens=r['reported_tokens'],
                model_step_s=model_ms/1000, wall_s=r['wall_seconds'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('trial',type=Path)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    data=review(args.trial)
    with args.out.open('x') as f:
        json.dump(data,f,indent=2)
        f.write('\n')

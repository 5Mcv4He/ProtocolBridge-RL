"""Reproduce the three obligations on ordered deletions, outside all agent sessions."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import json

from task_families.diagnostics_v1.objects import LEGAL, controls, parse, predict
from task_families.diagnostics_v1.oracle import GOALS, score
from task_families.diagnostics_v3.pool import HOME, ROOT, OLD, require, read, sha


def solve(c, rows):
    keys = LEGAL+controls(c)
    bins = {k:Counter() for k in GOALS}
    first = {}
    for n in range(1,len(rows)+1):
        for indices in combinations(range(len(rows)),n):
            seq = [rows[i] for i in indices]
            traces = [predict(c,seq,k) for k in keys]
            correct, alternate, *bad = traces
            require(correct==alternate,'Inconsistent ledger')
            flags = dict(detect=correct not in bad, isolate=len(set(traces))==1+len(bad),
                         shortest_exchange=n==c['depth']+1 and not any(correct)
                         and any(traces[keys.index('reject_full_exchange')]))
            for key,ok in flags.items():
                if ok:
                    bins[key][str(n)] += 1
                    if key not in first:
                        require(score(c,key,seq,traces)['reward']==1,'Wrong example')
                        first[key]=[i+1 for i in indices]
    return dict(nonempty=2**len(rows)-1,counts=bins,first_one_based=first)


def report():
    summary = HOME/'D/results.json'
    trial, = [t for t in read(summary)['rows'] if t['trial_id']=='av3-d-07']
    terminal, = [r for r in trial['grade_audit'] if r['evaluation_role']=='terminal']
    base = trial['base_task_id']
    c, = [c for c in read(OLD/'objects.json') if c['task_id']==base]
    artifact = HOME/'D/exchange'/trial['trial_id']/'artifacts'/(trial['final_sha256']+'.txt')
    require(sha(artifact)==terminal['source_sha256']==trial['final_sha256'] and not trial['final_public']
            and trial['outcome']['reward']==terminal['reward']==0 and terminal['goal']=='shortest_exchange'
            and terminal['verification_complete'] and c['depth']==3,'Wrong original trial')
    rows = parse(c,artifact.read_bytes())
    traces = [predict(c,rows,k) for k in LEGAL+controls(c)]
    own = score(c,terminal['goal'],rows,traces)
    require(own.items()<=terminal.items() and len(rows)==16,'Original ledger disagreement')
    return dict(source=sha(__file__),episode=sha(summary),original=sha(artifact),
                dependencies={n:sha(ROOT/n) for n in ('task_families/diagnostics_v1/objects.py',
                    'task_families/diagnostics_v1/oracle.py','experiments/activity-v1/objects.json')},
                terminal=own,offline=solve(c,rows),
                scope='One submitted file, one-based indices, independent reset per subset, count masks '
                      'not unique sequences. Only the 16-row original has industrial evidence here. '
                      'No supplementary reward, episode or qualification.')


if __name__=='__main__':
    print(json.dumps(report(),indent=2))

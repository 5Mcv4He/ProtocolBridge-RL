"""For each FIFO trial, did a different public test produce a different alarm history?"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json

from environment.ahb_banked_admission_v1 import archive_check
from task_families.diagnostics_v1.objects import LEGAL, controls, parse, predict
from task_families.diagnostics_v1.oracle import audit
from task_families.diagnostics_v3.pool import HOME as PREV, OLD, ROOT, read, sha, require

HOME = PREV.parent/'activity-v4'


def digest(value):
    return sha256(json.dumps(value,separators=(',',':')).encode()).hexdigest()


def capture(job,meta,c,raw,goal):
    root = job/'evidence'
    require(archive_check(job)=={str(f.relative_to(root)) for f in root.rglob('*') if f.is_file()}
            and read(job/'job.json')['exit_code']==0 and sha(job/'evidence.tgz')==meta['evidence_sha256']
            and (job/'candidate.json').read_bytes()==raw==(root/'candidate.json').read_bytes()
            and read(root/'request.json')['identity']['role']=='public'
            and sha(root/'bank.sv')==meta['input_sha256'],'Missing or unbound public input')
    log = (root/'grade/simulation.log').read_text()
    obs = audit(c,goal,parse(c,raw),log)
    # Some derived tasks add a length or starting-row restriction. Compare only pin facts.
    require(all(obs[k]==meta[k] for k in ('checked','detected','distinct_signatures'))
            and meta['compile_exit']==meta['simulation_exit']==0,'Wrong public pin trace')


def classify(src,events,traces,seen):
    level = ('same_bytes' if src in seen[0] else 'same_rows' if events in seen[1]
             else 'same_alarms' if traces in seen[2] else 'new_alarms')
    for current,items in zip((src,events,traces),seen):
        items.add(current)
    return level


def review(home,row,c,decision,archive=None):
    eid = row['trial_id']
    folder = home/'exchange'/eid
    manifest = read(folder/'manifest.json')
    require(sha(folder/'manifest.json')==row['manifest_sha256'],'Changed public exchange')
    reports = [g for g in row['grade_audit'] if g['evaluation_role']=='public']
    require(len(reports)==len(row['tests']),'Incomplete test evidence')
    seen = (set(),set(),set())
    items = []
    for t,g in zip(row['tests'],reports):
        h = t['sha256']
        require(t['received'] and g['source_sha256']==h and g['goal']==row['goal'],'Wrong test')
        if t['status']=='INVALID':
            require(not g['verification_complete'],'Invalid test measured')
            items.append(dict(action=t['action'],level='invalid'))
            continue
        files = [folder/name for name,v in manifest['files'].items()
                 if v==h and name.startswith('artifacts/')]
        require(files and all(sha(f)==h for f in files),'No preserved stimulus')
        raw = files[0].read_bytes()
        seq = parse(c,raw)
        traces = [predict(c,seq,k) for k in LEGAL+controls(c)]
        require(traces[0]==traces[1] and g['verification_complete']
                and len(traces)*len(seq)==g['checked'] and g['distinct_signatures']==len(set(traces))
                and sum(t!=traces[0] for t in traces[2:])==g['detected'],'Unverified model')
        if archive:
            job = archive/home.parent.name/home.name/'runs'/eid/'session'/('public-%02d'%t['action'])
            capture(job,g,c,raw,row['goal'])
        sig = digest(traces)
        items.append(dict(action=t['action'],level=classify(h,digest(seq),sig,seen),trace=sig))
    focus = (decision['final_public']=='UNTESTED' and not decision['remaining']
             and not decision['tests'].get('INVALID') and not decision['repeat_tests'])
    return dict(trial=eid,goal=row['goal'],base=c['task_id'],four_distinct_before_untested=focus,items=items)


def report(archive=None):
    prior = HOME/'public-decisions.json'
    decisions = {r['trial']:r for r in read(prior)['rows']}
    objects = {c['task_id']:c for c in read(OLD/'objects.json') if 'depth' in c}
    sources = [prior,HOME/'lineage.json',Path(__file__).resolve(),OLD/'objects.json',ROOT/'task_families/diagnostics_v1/objects.py',
               ROOT/'task_families/diagnostics_v1/oracle.py']
    rows = []
    for h in [PREV,HOME]:
        for f in sorted(h.glob('*/results.json')):
            for r in read(f)['rows']:
                if r['base_task_id'] in objects:
                    sources.append(f)
                    rows.append(review(f.parent,r,objects[r['base_task_id']],decisions[r['trial_id']],archive))
    expected = [r['trial'] for r in read(HOME/'lineage.json')['rows'] if r['family']=='fifo']
    require(sorted(r['trial'] for r in rows)==sorted(expected),'Missing trial')
    def table(group):
        return Counter(t['level'] for r in group for t in r['items'])
    focus = [r for r in rows if r['four_distinct_before_untested']]
    return dict(sources={str(f.relative_to(ROOT)):sha(f) for f in sources},
                scope='First matching class within a session. Exact six-channel alarm sequences including '
                      'length. Different inputs need not be interchangeable on a different device. '
                      'No final or held-out runs included. Trace similarity does not imply feedback delivery.',
                starts=len(rows),counts=table(rows),focus=table(focus),focus_trials=len(focus),
                focus_all_distinct=sum(all(i['level']=='new_alarms' for i in r['items']) for r in focus),
                checks=sum(1 for r in rows for i in r['items'] if i['level']!='invalid'),
                rows=rows)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives',type=Path,help='Also check every measured sequence against the actual public VCS logs')
    print(json.dumps(report(parser.parse_args().archives),indent=2))

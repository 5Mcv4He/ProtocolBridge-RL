"""Account for actual tool processes, including controls and independent replays."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from task_families.diagnostics_v3.pool import HOME as PRIOR, require, sha, read
from task_families.legacy_repair_v1.grade import intervals


HOME = PRIOR.parent/'activity-v4'


def inventory(private):
    window = read(HOME/'window.json')
    require(sha(private/'window.json')==sha(HOME/'window.json'),'Wrong accounting window')
    steps = defaultdict(Counter)
    evidence = []
    for path in sorted(private.rglob('deployment.json')):
        root = path.parent
        folder = root/'evidence/grade'
        conf = read(root/'evidence/request.json')
        require(read(path)['request']==conf and read(root/'job.json')['exit_code']==0,
                'Incomplete industrial job')
        name = path.relative_to(private).parts[0]
        if conf['module']=='task_families.io_timing_v1.runner':
            timing = read(folder/'timing.json')
            require(timing['dc']['exit']==timing['pt']['exit']==0,'Incomplete timing')
            steps['timing/'+name].update(builds=1,pt=1,dc_seconds=timing['dc']['seconds'],
                                        pt_seconds=timing['pt']['seconds'])
            evidence.append(sha(root/'evidence.tgz'))
            continue
        if conf['module']=='scripts.capsule_job_v4':
            info = read(folder/'result.json')
            require(info['compile_exit']==0 and not info.get('compile_reused') and info['cases']
                    and sorted(r['name'] for r in info['cases'])==sorted(f.parent.name for f in folder.glob('*/simulation.log')),
                    'Incomplete capsule')
            steps['capsules/'+conf['identity']['task']].update(builds=1,simulations=len(info['cases']),
                    grade_seconds=read(root/'evidence/elapsed.json')['seconds'])
            evidence.append(sha(root/'evidence.tgz'))
            continue
        metrics = read(folder/'run.json')
        names = sorted(f.stem for f in folder.glob('sim*.log'))
        require(names and all(metrics[n+'_exit']==0 for n in ['compile',*names])
                and set(metrics)=={n+'_'+k for n in ['compile',*names] for k in ('exit','seconds')},
                'Unaccounted simulation')
        name = path.relative_to(private).parts[0]
        steps['jobs/'+name].update(builds=1,simulations=len(names),compile_seconds=metrics['compile_seconds'],
                  simulation_seconds=sum(metrics[n+'_seconds'] for n in names))
        evidence.append(sha(root/'evidence.tgz'))
    for path in sorted(private.rglob('runtime.json')):
        if 'evidence' in path.parts:
            continue
        root = path.parent
        result = read(root/'result.json')
        require(result['compile_exit']==0 and not result.get('compile_reused') and result['cases']
                and sorted(r['name'] for r in result['cases'])==sorted(f.parent.name for f in root.glob('*/simulation.log')),
                'Unverified legacy cost')
        name = path.relative_to(private).parts[0]
        times = intervals(root)
        steps['campaigns/'+name].update(builds=1, simulations=len(result['cases']),
            compile_seconds=times['compile_seconds'],simulation_seconds=times['simulation_seconds'])
        evidence.append(sha(root/'result.json'))
    calls = {}
    for file in sorted(HOME.glob('*/results.json')):
        group = file.parent.name
        folder = private/group/'runs'
        sealed = read(file)
        require(sealed['started']==read(folder/'results.json')['records']
                and len(sealed['started'])==len(list(folder.glob('*/started.json'))),'Starts missing')
        rows = sealed['rows']
        calls[group] = dict(starts=len(rows),requests=sum(r['model_responses'] for r in rows),
            tools=sum(r['calls'] for r in rows),executed=sum(r['executed'] for r in rows),
            tokens=sum(r['resources']['tokens'] for r in rows),seconds=sum(r['execution_seconds'] for r in rows),
            model_step_seconds=sum(r['resources']['model_step_wall_seconds'] for r in rows),
            export_seconds=sum(read(folder.parent/(r['trial_id']+'-export.json'))['wall_seconds'] for r in rows))
    totals = {kind:sum((q for k,q in steps.items() if k.startswith(kind+'/')),Counter())
              for kind in ('jobs','campaigns','timing','capsules')}
    builds = sum(t['builds'] for t in totals.values())
    sims = sum(t['simulations'] for t in totals.values())
    total = sum((Counter(t) for t in calls.values()),Counter())
    require(total['starts']==len(list(private.glob('*/runs/*/started.json')))<=window['max_starts']
            and builds==len(evidence)<=window['max_new_grade_jobs'] and sims<=window['max_simulations'],
            'Budget or collection mismatch')
    return dict(source=sha(__file__),window=sha(HOME/'window.json'),total=total,groups=calls,
                builds=builds,simulations=sims,vcs=builds-totals['timing']['builds'],dc=totals['timing']['builds'],pt=totals['timing']['pt'],breakdown=steps,by_clock=totals,
                evidence=sha256(json.dumps(evidence).encode()).hexdigest(),
                scope='Includes held-out execution costs only, never held-out scores. Jobs use process wall, '
                      'Legacy bridge solver uses file intervals including transfer. Co-located capsules use grade wall. Trial seconds include '
                      'evaluation and model steps. Do not add overlapping clocks. Excludes setup and offline analysis.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path)
    print(json.dumps(inventory(parser.parse_args().private),indent=2,sort_keys=True))

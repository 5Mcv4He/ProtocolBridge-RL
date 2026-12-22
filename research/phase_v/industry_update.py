"""Append diagnostic tool executions to the original physical meter, preserving sample scope."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6.coverage import digest,freeze,require,read
from . import change_review,consume,industrial,priority_collision as pc,release,rule_pairs as rp


def report(root,prefix):
    results = release.DATA/'results'
    history = consume.single(read(results/'industry.jsonl'))
    jobs = list(industrial.meter())
    require(history['root']==release.CURRENT and history['total']==industrial.tally(jobs)
            and history['panels']=={r['bank']:r['pin'] for r in jobs},'Physical meter drift')
    submitted = {r['trial']:r['source'] for r in consume.rows(root,release.CURRENT,phase='V')
                 if r['submitted']}
    scope = set(history['sample']['trials'])
    require(scope=={e['trial'] for e in jobs if e['tool']=='simv' and e.get('trial') and not e['exit']},
            'Original trial set changed')
    files = {submitted[t] for t in scope}
    paths = sorted(results.glob('*-vcs.jsonl'))
    require({p.stem for p in paths}=={'conflict-vcs','priority-vcs','response-vcs','rule-vcs'},
            'Review scope changed')
    witnesses = list(change_review.challenges(root,prefix))
    expected = {info['control']:info for info,m,code in witnesses}
    extra = []
    linked = set()
    for path in paths:
        for r in read(path):
            require(rp.sim.observation(r)==r['expect'],'Unexpected VCS output')
            if path.stem=='response-vcs':
                require(expected.pop(r['control']).items()<=r.items() and
                        r['delivery']==submitted[r['trial']],'Mismatched trial')
                linked.add(r['trial'])
            if path.stem=='priority-vcs' and r['control'].startswith('delivery'):
                require(r['delivery']==pc.FILE and all(submitted[t]==pc.FILE for t in pc.TRIALS),
                        'Unexpected shared file')
            for name,tool in [('compile','VCS'),('run','simv')]:
                require(r[name+'_exit']==0 and r[name+'_seconds']>0,'Incomplete additional job')
                extra.append(dict(tool=tool,seconds=r[name+'_seconds']))
    require(not expected,'Unreconciled jobs')
    combined = files|{pc.FILE}|{submitted[t] for t in linked}
    return dict(root=release.CURRENT,original=digest(results/'industry.jsonl'),
                extra={p.stem:digest(p) for p in paths},increment=industrial.tally(extra),
                total=industrial.tally(jobs+extra),original_trials=len(scope),submissions=len(submitted),
                response_trials=sorted(linked),new_trials=sorted(linked-scope),
                trial_bound=len(scope|linked),shared_file=pc.FILE,
                original_files=len(files),all_simulated_files=len(combined),
                submitted_files=len(set(submitted.values())))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    result = report(args.root,args.prefix)
    print(result)
    print(freeze(args.out,[result]))

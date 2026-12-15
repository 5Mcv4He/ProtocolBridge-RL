"""Derive a deletion-only FIFO exercise from an observed, overlong legal witness."""
import argparse
from itertools import combinations
from pathlib import Path

from environment.ahb_admission_v1 import write_new
from research.trajectory_uses import load_training
from task_families.diagnostics_v1.objects import parse, predict, LEGAL, controls
from task_families.diagnostics_v1.oracle import score
from task_families.diagnostics_v2.pool import HOME, read, resolve, sha, require


def deletion_only(initial,rows):
    remaining=iter(initial)
    return bool(rows) and all(any(r==x for x in remaining) for r in rows)


def derive(group,trial,action):
    require(group in ('N','F'),'Diagnostic group required')
    record,=[r for r in read(HOME/group/'results.json')['rows'] if r['trial_id']==trial]
    require(record['goal']=='shortest_exchange','Not a minimal reproducer')
    folder=HOME/group/'exchange'/trial
    episode,=load_training(folder/'manifest.json',record['manifest_sha256'])
    tests=[e for e in episode['tool_events'] if e['executed'] and e['action']['tool']=='test']
    event,=[e for e in tests if e['action_index']==action]
    obs=event['observation']
    job=record['grade_audit'][tests.index(event)]
    src=folder/'artifacts'/(obs['source_sha256']+'.txt')
    meta,_,plan,_=resolve(record['base_task_id'],record['goal'])
    c=plan['contract']
    require(meta['task_id']==episode['task_id'] and event['observation_delivered']
            and job['evaluation_role']=='public' and job['goal']==record['goal']
            and job['compile_exit']==job['simulation_exit']==0 and obs['status']=='FAIL'
            and obs['source_sha256']==job['source_sha256']==sha(src),'Unbound failure')
    initial=parse(c,src.read_bytes())

    def verdict(rows):
        traces=[predict(c,rows,k) for k in LEGAL+controls(c)]
        return score(c,record['goal'],rows,traces)

    target='reject_full_exchange'
    require(not any(predict(c,initial,'direct')) and any(predict(c,initial,target))
            and len(initial)>c['depth']+1 and all(job[k]==v for k,v in verdict(initial).items()),
            'Requires a witnessed, legal but overlong exchange')
    # From empty, no cycle adds more than one item. The first full exchange
    # therefore takes at least depth + 1 cycles. Keep the original event IDs.
    for subset in combinations(initial,c['depth']+1):
        reduced=list(subset)
        if verdict(reduced)['reward']==1:
            return src,meta,initial,reduced
    raise ValueError('No admissible deletion witness')


def build(group,trial,action,out):
    src,meta,initial,reduced=derive(group,trial,action)
    out=Path(out)
    workspace=out/'workspace'
    workspace.mkdir(parents=True)
    (workspace/'tests.json').write_bytes(src.read_bytes())
    spec=(Path('tasks')/meta['task_id']/'spec.md').read_text()
    (workspace/'spec.md').write_text(spec.replace('Replace only',
        'The supplied trace exposes the target but runs too long. Delete whole rows only. '
        'Preserve order and all IDs, including unused pin values. Replace only'))
    proof=dict(parent=meta['task_id'],gate=meta['gate_sha256'],trial=trial,public_action=action,
               initial=sha(src),spec=sha(workspace/'spec.md'),initial_length=len(initial),
               minimum=len(reduced),restriction='ordered_subsequence',model_qualified=False)
    write_new(out/'source.json',proof)
    return proof


def grade(grader,initial,source,dest,role):
    """Restriction is additional to the complete original checker objective."""
    rows=parse(grader.c,Path(source).read_bytes())
    require(grader.goal=='shortest_exchange' and deletion_only(initial,rows),'Invalid deletion')
    digest=sha(source)
    result=grader.grade(source,dest,role)
    require(result['source_sha256']==digest==sha(source),'Changed reduction')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('group')
    parser.add_argument('trial')
    parser.add_argument('action',type=int)
    parser.add_argument('out',type=Path)
    print(build(**vars(parser.parse_args())))

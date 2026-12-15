"""Offline batch replay. Rebuild exchanges from sealed episodes in trusted storage."""
import argparse
import json
from pathlib import Path

from scripts.activity_pool_v3 import _resolve, catalog
from scripts.activity_replay_v3 import review
from scripts.native_exchange import export
from scripts.native_exchange_nested_v1 import export as nested_export
from research.trajectory_uses import load_training
from task_families.diagnostics_v3.pool import HOME, read, require, sha


def audit(private, output, groups):
    # Reuse eligibility discovery only within this read-only audit. Every
    # episode still rebinds its own runner and rechecks its raw job evidence.
    qualified = list(catalog())
    verified = []
    for group in groups:
        require(group in ('E','C','S','D','R','X'), 'Unknown cohort')
        phase = HOME/group
        design = read(HOME/(group+'-plan.json'))
        public = read(phase/'results.json')
        held = read(phase/'independent.json')['rows']
        batch = private/group/'runs'
        names = [r['trial_id'] for r in public['rows']]
        require(public['started'] == read(batch/'results.json')['records']
                and names == [r['episode_id'] for r in public['started']]
                and names == [r['trial_id'] for r in held]
                and sorted(names) == sorted(f.parent.name for f in batch.glob('*/started.json'))
                and len(names) == len(set(names)) and design['window_sha256'] == sha(HOME/'window.json'),
                'Missing or changed starts')
        for i, row in enumerate(public['rows']):
            planned = design['episodes'][i]
            eid = names[i]
            require(eid == planned['trial_id'] and eid == f'av3-{group.lower()}-{i:02}', 'Wrong order')
            root = batch/eid
            path = root/'freeze.json'
            require(sha(path) == planned['frozen_plan_sha256'], 'Wrong plan')
            engine, trial = _resolve(read(path), qualified)
            require(eid == trial and engine.RUNNER == planned['runner'], 'Unqualified profile')
            jobs, independent = review(root)
            require(jobs == row['grade_audit'] and independent == held[i]['independent'], 'Grade mismatch')
            dest = output/eid
            # v9 manifests include the exact exporter hash. The nested build counter
            # was introduced after D and before R. Preserve both sealed versions.
            emit = nested_export if group in ("R","X") else export
            emit(path, batch, dest)
            h = sha(dest/'manifest.json')
            require(h == row['manifest_sha256'], 'Changed export')
            example, = load_training(dest/'manifest.json', h)
            require(example['task_id'] == row['task_id'], 'Wrong task')
            if not row.get('visibility'):
                ref = phase/'exchange'/eid
                require(h == sha(ref/'manifest.json') and
                        all(sha(ref/n) == sha(dest/n) == digest
                            for n, digest in read(dest/'manifest.json')['files'].items()), 'Changed public file')
            verified.append(dict(trial=eid, manifest_sha256=h, reviewed_jobs=len(jobs),
                                 independent_reviewed=independent is not None))
    require(qualified == list(catalog()), 'Inventory changed during replay')
    return verified


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('private', type=Path)
    cli.add_argument('output', type=Path)
    cli.add_argument('groups', nargs='+')
    args = cli.parse_args()
    args.output.mkdir(parents=True)
    result = audit(args.private, args.output, args.groups)
    print(json.dumps(dict(replayed=result, source=sha(__file__)), indent=2))

"""Detect exact cross-window reuse of nonempty engineering inputs and edits, excluding reserved files."""
from collections import defaultdict
import argparse
import json
from pathlib import Path

from research.trajectory_uses import inventories, load_training
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha


def artifacts(row):
    for key, item in (row.get('task_inputs') or {}).items():
        if 'initial' in key and isinstance(item,dict):
            yield 'initial',item
    for event in row.get('tool_events') or []:
        action = event.get('action') or {}
        if event.get('executed') and action.get('tool')=='edit' and action.get('content_artifact'):
            yield 'edit-'+str(event['action_index']),action['content_artifact']
    if row.get('final_submission'):
        yield 'final',row['final_submission']


def report(v2_manifest):
    inv = HOME/'results/inventory.json'
    catalog = read(inv)
    current = {item['sha256'] for item in catalog['exports']}
    old = defaultdict(list)
    new = defaultdict(list)
    episodes = set()
    totals = dict(legacy=0,current=0)
    for file,digest in inventories(ROOT,inv,v2_manifest):
        target = new if digest in current else old
        for record in load_training(file,digest):
            episode = record['episode_id']
            require(episode not in episodes,'Duplicate episode')
            episodes.add(episode)
            if not record.get('tool_events'):
                continue
            totals['current' if target is new else 'legacy'] += 1
            for role,item in artifacts(record):
                path = file.parent/item['file']
                require(item['file'].startswith('artifacts/') and sha(path)==item['sha256'],
                        'Missing proof for artifact')
                if path.read_bytes().strip() in (b'',b'[]',b'{}'):
                    continue
                target[item['sha256']].append(dict(episode=episode,task=record['task_id'],role=role))
    require(sum(totals.values())==catalog['available_tool_trajectories']
            and totals['current']==catalog['new_complete_exchange_records'],'Unexpected replay coverage')
    def final_only(mapping):
        return {key for key,rows in mapping.items() if any(r['role']=='final' for r in rows)}
    shared = sorted(old.keys() & new.keys())
    return dict(sources={str(p.relative_to(ROOT)):sha(p) for p in
                [inv,ROOT/'research/trajectory_uses.py',Path(__file__).resolve()]},
                scope='Exact bytes only in exported training-side tool records. Initial, executed edit content '
                      'where available, and submissions. No placeholders. Missing links do not imply independence.',
                audited=totals,unique_old=len(old),unique_new=len(new),
                final_overlap=sorted(final_only(old) & final_only(new)),
                linked_current=len({r['episode'] for h in shared for r in new[h]}),
                linked_old=len({r['episode'] for h in shared for r in old[h]}),
                shared={h:dict(legacy=old[h],current=new[h]) for h in shared})


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('v2_manifest',type=Path)
    print(json.dumps(report(cli.parse_args().v2_manifest),indent=2))

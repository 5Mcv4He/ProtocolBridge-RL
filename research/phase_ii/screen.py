"""Secondary eligibility only. Never change observed outcomes or past randomized assignments."""
ROUTER='x2p_three_target_router_v5'
REASON='router_ownership_review'


def paused(task):
    return task['family']==ROUTER


def query(index,profiles):
    """Apply the additional hold after full source and existing quality checks."""
    from environment import task_pool_v13
    pool = task_pool_v13.query(index,profiles)
    held = list(pool['withheld'])
    ready = []
    for item in pool['tasks']:
        if paused(item):
            held.append(dict(task_id=item['task_id'],family=ROUTER,reason=REASON))
        else:
            ready.append(item)
    if len(ready)+len(held)!=pool['source_matched_count']:
        raise ValueError('Unaccounted material')
    return dict(pool,schema='phase-ii-reviewed-pool',count=len(ready),tasks=ready,
                withheld=held,review_sha256=task_pool_v13.sha(__file__))


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('index',type=Path)
    p.add_argument('profiles',type=Path)
    args=p.parse_args()
    print(json.dumps(query(args.index,json.loads(args.profiles.read_text())),indent=2))

"""Suspend only consumers that apply the single-target lexical AHB gate."""
import argparse
import json

from environment.task_pool_v11 import query as prior
from environment.ahb_backend_v1 import ROOT, read, sha

AFFECTED = ('ahb_to_apb_v1', 'ahb_to_apb_banked_v1')
REVIEW = ROOT/'experiments/rollout-calibration-v2/header-review.json'


def query(index):
    pool = prior(index)
    hold = read(REVIEW)
    if (hold['domains'] != list(AFFECTED) or hold['status'] != 'suspended'
            or sha(ROOT/hold['source']) != hold['source_sha256']):
        raise ValueError('Header review scope changed')
    ready, withheld = [], list(pool['withheld'])
    for task in pool['tasks']:
        if task.get('domain') in AFFECTED:
            withheld.append(dict(task, status='quality_review_suspended', review_ids=[hold['id']]))
        else:
            ready.append(task)
    if len(ready)+len(withheld) != pool['source_matched_count']:
        raise ValueError('Unaccounted task')
    return dict(pool, schema='qualified-task-pool-v12', count=len(ready), tasks=ready,
                withheld=withheld, header_review_sha256=sha(REVIEW))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('index')
    print(json.dumps(query(parser.parse_args().index), indent=2))

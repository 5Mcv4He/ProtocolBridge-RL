"""Apply a post-admission observation hold to the frozen v9 pool index.

Do not rewrite v9's review file. It is an immutable producer dependency of
already frozen material studies, including otherwise unaffected AHB tasks.
"""
import argparse
import json
from pathlib import Path

from environment.task_pool_v9 import query as prior
from environment.ahb_backend_v1 import read, sha, ROOT

REVIEW = ROOT/'verification_components/composed-reset-hold-v1.json'


def restrict(pool, hold):
    if (hold['domain'] != 'composed_v2' or hold['status'] != 'suspended'
            or hold['runner'] != 'environment.native_tools.run_composed_v1'):
        raise ValueError('Unknown review scope')
    ready = []
    withheld = list(pool['withheld'])
    for task in pool['tasks']:
        if task['runner'] == hold['runner']:
            withheld.append(dict(task, status='quality_review_suspended', review_ids=[hold['id']]))
        else:
            ready.append(task)
    if len(ready)+len(withheld) != pool['source_matched_count']:
        raise ValueError('Unaccounted pool entry')
    return dict(pool, schema='qualified-task-pool-v10', count=len(ready), tasks=ready,
                withheld=withheld)


def query(index):
    hold = read(REVIEW)
    if sha(ROOT/hold['evidence']) != hold['evidence_sha256']:
        raise ValueError('Quality review evidence changed')
    result = restrict(prior(index),hold)
    result['composed_review_sha256'] = sha(REVIEW)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('index')
    print(json.dumps(query(parser.parse_args().index),indent=2))

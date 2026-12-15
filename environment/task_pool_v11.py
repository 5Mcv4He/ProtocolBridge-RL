"""Lift the v10 observation hold only for individually requalified builds."""
import argparse
import json
from pathlib import Path

from environment.task_pool_v10 import query as restricted, REVIEW
from environment.ahb_backend_v1 import ROOT, sha, read

RELEASE = ROOT/'experiments/rollout-calibration-v2/reset-release.json'


def eligible(task, release):
    if task.get('review_ids') != [read(REVIEW)['id']]:
        return False
    if release['hold_sha256'] != sha(REVIEW) or release['schema']!='reset-release-v4':
        raise ValueError('Unexpected scope')
    if release['observer_sha256'] != sha(ROOT/'task_families/composed_reset_v4.py'):
        raise ValueError('Observation dependency changed')
    for row in release['instances']:
        if row['task_id'] != task['task_id'] or row['admission_sha256'] != task['admission_sha256']:
            continue
        admission = read(task['admission'])
        manifest = Path(admission['package'])/'family-manifest.json'
        audit = admission['control_audit']
        return (sha(task['admission'])==row['admission_sha256']
                and sha(manifest)==task['package_manifest_sha256']==row['manifest_sha256']
                and read(manifest).get('observer_revision')=='pre-assertion-v4'
                and audit['control_layer_qualified'] is True
                and audit['positive_runs']==4 and audit['negative_controls']==38
                and row['runtime_sha256']==admission['runtime_qualification_sha256']
                and row['control_report_sha256']==audit['control_report_sha256'])
    return False


def query(index):
    # v10 independently verifies the full instance bank, qualification,
    # execution configuration and sources before applying the observation hold.
    checked = restricted(index)
    release = read(RELEASE)
    ready, held = list(checked['tasks']), []
    for row in checked['withheld']:
        if eligible(row,release):
            task = dict(row, status='source_matched_runnable')
            del task['review_ids']
            ready.append(task)
        else:
            held.append(row)
    if len(ready)+len(held)!=checked['source_matched_count']:
        raise ValueError('Pool count drift')
    return dict(checked,schema='qualified-task-pool-v11',tasks=ready,withheld=held,
                count=len(ready),release_sha256=sha(RELEASE))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('index')
    print(json.dumps(query(parser.parse_args().index),indent=2))

"""Produce a reviewed-field evidence index without raw inputs or simulator logs."""
import argparse
import json
from pathlib import Path
from .audit import audit
from .campaign import ROOT, sha
from .challenge import challenge


def report(directory,config):
    r = audit(directory,config)
    checks = challenge(directory,config)
    rows = r.pop('rows')
    records = []
    for row in rows:
        verdict = row['verdict']
        record = dict(control=row['name'],source_sha256=row['source_sha256'],
                      reset=row['phase'],target=row['reset_target'],pipeline=row['pipeline'],
                      execution=row['execution'],category=verdict['category'])
        if verdict['reward']==1:
            record.update(activity=verdict['activity'],switches=verdict['switches'])
        else:
            # Drop transaction values after the name of the witnessed violation.
            record.update(reason=verdict['diagnostic'].split(' id=')[0])
        records.append(record)
    return dict(r,observations=records,offline_challenges=checks['rejected'],
                review_sources={str(p.relative_to(ROOT)):sha(p) for p in
                                [Path(__file__).resolve().with_name(f) for f in
                                 ('audit.py','challenge.py','report.py','qualify.py')]+
                                [ROOT/'environment'/f for f in
                                 ('frozen_eda_job_v1.py','durable_job.py','ahb_banked_admission_v1.py')]})


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory')
    parser.add_argument('config')
    args = parser.parse_args()
    print(json.dumps(report(args.directory,args.config),indent=2))

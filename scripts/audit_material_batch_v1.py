"""Offline audit of completed cross-domain instance batches, including costs.

Replays actual instance gates and execution identities; no remote collection,
new compilation, simulation, or model invocation. Partial batches remain raw
research evidence and cannot obtain a complete-batch receipt here.
"""
import argparse
from pathlib import Path
from environment.material_admission_batch_v1 import (
    ADAPTERS, read, validate, deployment, verify_request, measured_cost, sha, save)


def audit(planfile, directory):
    planfile, directory = Path(planfile), Path(directory)
    plan = validate(read(planfile))
    frozen = directory / 'plan.json'
    if frozen.read_bytes() != planfile.read_bytes():
        raise ValueError('Execution and requested plans differ')
    records = []
    for index, row in enumerate(plan['instances']):
        d = directory / ('instance-%02d' % index)
        identity = dict(role='material_instance_admission', plan_sha256=sha(frozen),
                        index=index, domain=row['domain'], manifest_sha256=row['manifest_sha256'])
        files, module, args, _, _ = deployment(row)
        verify_request(d, files, module, args, identity)
        a = ADAPTERS[row['domain']].validate(d / 'admission.json', row['config'])
        job = read(d / 'job.json')
        if job.get('status') != 'finished' or job.get('exit_code') != 0:
            raise ValueError('Instance job did not finish successfully')
        seconds = job['ended'] - job['started']
        if seconds < 0:
            raise ValueError('Invalid execution interval')
        expected = dict(identity=identity, task_id=a['task_id'], domain=row['domain'],
                        execution_seconds=seconds, evidence_sha256=sha(d / 'evidence.tgz'),
                        model_calls=0, status='admitted', admission_sha256=sha(d / 'admission.json'),
                        cost=measured_cost(row['domain'], d / 'evidence'))
        if read(d / 'receipt.json') != expected:
            raise ValueError('Instance outcome, execution identity or measured cost differs')
        records.append(expected)
    expected = dict(schema='material-admission-batch-results-v1', requested=len(plan['instances']),
                    records=records, admitted=len(records), complete=True,
                    execution_seconds=sum(r['execution_seconds'] for r in records), model_calls=0)
    if read(directory / 'result.json') != expected or read(directory / 'progress.json') != records:
        raise ValueError('Completed batch summary differs from actual instance records')
    return dict(schema='material-batch-offline-audit-v1', complete=True,
                admitted=len(records), plan_sha256=sha(planfile), result_sha256=sha(directory / 'result.json'),
                auditor_sha256=sha(__file__), execution_seconds=expected['execution_seconds'],
                compile_count=sum(r['cost']['compile_count'] for r in records),
                simulation_count=sum(r['cost']['simulation_count'] for r in records),
                compile_seconds=sum(r['cost']['compile_seconds'] for r in records),
                simulation_seconds=sum(r['cost']['simulation_seconds'] for r in records),
                new_eda_calls=0, model_calls=0)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('plan'); p.add_argument('directory'); p.add_argument('out')
    a = p.parse_args()
    if Path(a.out).exists():
        raise ValueError('Preserve prior audit output')
    save(a.out, audit(a.plan, a.directory))

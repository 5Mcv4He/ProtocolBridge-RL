"""Routed admission combines local controls, actual Session and scoped common proofs."""
import argparse
from pathlib import Path

from environment.ahb_admission_v1 import RECEIPT_SOURCES, runtime_check, write_new
from environment.ahb_router_classification_v1 import FILES, check, replay, read, require, sha, ROOT

DOMAIN = 'ahb_router_v1'
SCHEMA = 'ahb-router-admission-v1'
GATE_SOURCES = sorted(set(FILES + RECEIPT_SOURCES + ['environment/ahb_router_admission_v1.py']))


def receipt(session, challenge_session, classification, runtime, config):
    session, challenge_session, classification, runtime = (
        Path(x).resolve() for x in (session, challenge_session, classification, runtime))
    common = runtime_check(runtime, config)
    cfg = read(config)
    require(common['limits'] == dict(max_actions=20, max_tests=2, max_requests=20)
            and common['environment_entry_sha256'] == cfg['environment_entry_sha256']
            and common['toolchain'] == cfg['toolchain'], 'Different runtime conditions')
    # Only the permission and budget mechanisms are shared with single-target AHB.
    # Each new instance must also supply all its own control and Session archives.
    reviews = check(challenge_session, config, classification)
    actual = replay(session, config)
    controls = Path(read(session/'freeze.json')['controls'])
    p = controls/'package'
    require(sha(controls/'evidence.tgz') == actual['controls_archive_sha256'] and
            actual['task_id'] == read(p/'contract.json')['task_id'], 'Instance provenance differs')
    return dict(schema=SCHEMA, family=DOMAIN, task_id=actual['task_id'], package=str(p),
                package_manifest_sha256=sha(p/'manifest.json'), config_sha256=sha(config),
                session=str(session), session_sha256=sha(session/'result.json'),
                grade_archives=[x['archive_sha256'] for x in actual['grades']],
                controls_archive_sha256=actual['controls_archive_sha256'],
                trace_sha256=actual['trace_sha256'], runtime=str(runtime), runtime_sha256=sha(runtime),
                classification=str(classification), challenge_session=str(challenge_session),
                classification_plan_sha256=reviews['plan_sha256'],
                classification_sha256=sha(classification/'review.json'),
                sources={n:sha(ROOT/n) for n in GATE_SOURCES},
                requires_native_qualification=True)


def validate(path, config):
    r = read(path)
    require(r.get('schema') == SCHEMA and r.get('config_sha256') == sha(config),
            'Wrong admission profile')
    expected = receipt(r['session'], r['challenge_session'], r['classification'], r['runtime'], config)
    require(expected == r, 'Admission source, task or evidence mismatch')
    return expected


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    for name in ('session','challenge_session','classification','runtime','config','out'):
        ap.add_argument(name)
    args = vars(ap.parse_args())
    path = args.pop('out')
    result = receipt(**args)
    write_new(path, result)
    print(validate(path, args['config'])['task_id'])

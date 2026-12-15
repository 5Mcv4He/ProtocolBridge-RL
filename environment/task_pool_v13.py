"""Opt-in ANSI consumption for individually reviewed single-target AHB tasks.

The original index and v12 keep their holds. Without both the private SDK
evidence and the release for an exact instance, no new runner is selectable.
"""
import argparse
import json
from pathlib import Path

from environment import ahb_consumer_v3 as consumer
from environment.ahb_backend_v1 import read, sha, ROOT
from environment.ahb_banked_admission_v1 import archive_check
from environment.ahb_semantic_v2 import MODULE, EXECUTION_FILES, EXTRA
from task_families.ahb_to_apb_v1.grade_audit import audit
from task_families.router_v3.toolchain import check as toolchain
from environment.task_pool_v12 import query as previous, REVIEW, AFFECTED

STUDY = ROOT/'experiments/semantic-calibration-v1'
RELEASE = STUDY/'release.json'
PRODUCERS = ['environment/task_pool_v%d.py' % i for i in range(1, 14)] + [
    'experiments/semantic-calibration-v1/release.json',
    'experiments/semantic-calibration-v1/source-review.json',
    'experiments/rollout-calibration-v2/header-review.json',
    'experiments/rollout-calibration-v2/reset-release.json',
    'verification_components/composed-reset-hold-v1.json',
    'verification_components/quality-reviews-v1.json']


def replay_grade(folder, backend, role):
    """Verify the actual bounded ANSI execution from the archive, without SSH."""
    backend.check()
    evidence = folder/'evidence'
    source = sha(folder/'candidate.sv')
    if consumer.source_policy((folder/'candidate.sv').read_text()) is not None:
        raise ValueError('Unexpected rejected source')
    archived = archive_check(folder)
    required = {str(f.relative_to(evidence)) for f in evidence.rglob('*') if f.is_file()}
    request = read(evidence/'request.json')
    job = read(folder/'job.json')
    if (required != archived or job['status'] != 'finished' or job['exit_code'] != 0
            or request != read(folder/'deployment.json')['request']
            or request['identity'] != backend.identity(role, source) or request['module'] != MODULE
            or any(request['files'][k]!=backend.sources[k] for k in EXECUTION_FILES+EXTRA)
            or any(sha(evidence/n)!=request['files'][n] for n in
                   ('config.json','input.json','candidate.sv','contract.json'))
            or sha(evidence/'candidate.sv') != source
            or sha(evidence/'input.json') != backend.input_sha256[role]
            or sha(evidence/'contract.json') != sha(backend.package/'contract.json')
            or read(evidence/'config.json') != {k:backend.cfg[k] for k in ('eda_env_script','ahb','apb')}):
        raise ValueError('Grade provenance changed')
    raw = read(evidence/'grade/result.json')
    checked = audit(evidence/'grade',backend.contract,read(backend.inputs[role]),source)
    toolchain(checked['toolchain'],backend.cfg['toolchain'])
    replay = dict(raw,package_manifest_sha256=backend.manifest_sha256,
                  input_sha256=backend.input_sha256[role],evidence_sha256=sha(folder/'evidence.tgz'),
                  audit=checked)
    if replay != read(folder/'result.json') or raw['inputs']['environment_entry'] != backend.cfg['environment_entry_sha256']:
        raise ValueError('Adapter differs from independent grade')
    return replay


def check_profile(domain, folder, config, entry):
    if domain not in AFFECTED or entry['domain'] != domain:
        raise ValueError('Unrecognized consumer domain')
    proof = Path(folder)/'qualification.json'
    negative = proof.parent/'negative'
    if (sha(proof) != entry['proof_sha256'] or sha(config) != entry['config_sha256']
            or sha(negative/'result.json') != entry['negative_result_sha256']):
        raise ValueError('Unbound consumer proof')
    consumer.verify(proof, config, domain)
    plan = read(proof.parent/'plan.json')
    row, = plan['trials']
    if row['task_id'] != entry['representative'] or sha(row['admission']) != row['admission_sha256']:
        raise ValueError('Unexpected mechanism instance')
    instance = consumer.validate_instance(domain,row['admission'],config)
    package = instance['package']
    b = consumer.backend(package,instance['package_manifest_sha256'],config,row['inputs'],row['seeds'])
    for role, sub in [('public','episode/session/public-04'), ('terminal','episode/session/terminal'),
                      ('heldout','episode/reserved-evaluation'), ('public','negative')]:
        replay_grade(proof.parent/sub,b,role)
    header = (ROOT/read(REVIEW)['source']).read_text()
    for name, file in [('reference_direct', proof.parent/'episode/session/submission/bridge.sv'),
                       ('address_identity', negative/'candidate.sv')]:
        if file.read_bytes() != consumer.regroup(package, header, name).encode():
            raise ValueError('Unrelated challenge')
    fail = read(negative/'result.json')
    if (fail['category'] != 'transaction_functional_error' or fail['reward'] != 0
            or fail['evaluation_role'] != 'public' or not fail['runs']
            or fail['input_sha256'] != row['input_sha256']['public']
            or fail['source_sha256'] != sha(negative/'candidate.sv')
            or fail['evidence_sha256'] != sha(negative/'evidence.tgz')):
        raise ValueError('Missing real functional rejection')
    return str(proof.resolve())


def match(task, row):
    return (task['review_ids'] == [read(REVIEW)['id']]
            and task['domain'] in AFFECTED and task['domain'] == row['domain']
            and task['task_id'] == row['task_id'] and row['status'] == 'suspended'
            and task['package_manifest_sha256'] == row['manifest']
            and task['admission_sha256'] == row['admission_sha256'])


def query(index, profiles):
    """profiles maps either or both affected domains to local proof folders."""
    if not isinstance(profiles, dict) or set(profiles) - set(AFFECTED):
        raise ValueError('Unexpected profile selection')
    result = previous(index)
    if not profiles:
        return result
    release = read(RELEASE)
    study = STUDY/'source-review.json'
    if (release['schema'] != 'ahb-ansi-release-v3' or sha(REVIEW) != release['review_sha256']
            or sha(study) != release['source_review_sha256']):
        raise ValueError('Unrecognized release')
    by_id = {x['task_id']:x for x in read(study)['rows']}
    ready, pending = list(result['tasks']), []
    proofs = {}
    for task in result['withheld']:
        domain = task['domain']
        row = by_id.get(task['task_id'])
        if domain not in profiles or not row or not match(task, row):
            pending.append(task)
            continue
        if domain not in proofs:
            proofs[domain] = check_profile(domain, profiles[domain], task['config'], release['profiles'][domain])
        if task['config_sha256'] != release['profiles'][domain]['config_sha256']:
            raise ValueError('Different execution environment')
        # previous() has already replayed the complete gate for this instance.
        package = Path(read(task['admission'])['package'])
        controls = sorted((package/'controls').glob('*.sv'))
        if (not controls or len(controls) != row['controls_checked']
                or any(consumer.source_policy(c.read_text()) for c in controls+[package/'workspace/bridge.sv'])):
            raise ValueError('Source policy no longer admits instance bank')
        proof = proofs[domain]
        item = dict(task, runner=consumer.RUNNER, consumer_qualification=proof,
                    consumer_qualification_sha256=sha(proof), status='source_matched_runnable')
        del item['review_ids']
        ready.append(item)
    if len(ready)+len(pending) != result['source_matched_count']:
        raise ValueError('Unaccounted material')
    return dict(result, schema='qualified-task-pool-v13', count=len(ready), tasks=ready,
                withheld=pending, ansi_release_sha256=sha(RELEASE))


def prepare(index, profiles, task_id, input_plan, trial_id, max_output_tokens=4096):
    """Construct one new plan in memory. The caller freezes it before launch."""
    if not isinstance(trial_id, str) or not trial_id.replace('-', '').replace('_', '').isalnum():
        raise ValueError('Invalid episode identity')
    if type(max_output_tokens) != int or not 1 <= max_output_tokens <= 8192:
        raise ValueError('Invalid output bound')
    pool = query(index, profiles)
    item, = [r for r in pool['tasks'] if r['task_id'] == task_id and r['runner'] == consumer.RUNNER]
    a = consumer.validate_instance(item['domain'], item['admission'], item['config'])
    b = consumer.backend(a['package'], a['package_manifest_sha256'], item['config'],
                         input_plan['inputs'], input_plan['seeds'])
    trial = dict(trial_id=trial_id, task_id=task_id, admission=item['admission'],
                 admission_sha256=item['admission_sha256'], inputs=input_plan['inputs'],
                 seeds=input_plan['seeds'], input_sha256=b.input_sha256)
    return dict(schema='native-engineering-material-study-v5', runner=consumer.RUNNER,
                mode='model', domain=item['domain'], model='deepseek-flash', reasoning_effort='off',
                max_trials=1, max_actions=20, max_requests=20, max_tests=2,
                max_output_tokens=max_output_tokens, max_solver_seconds=900,
                max_terminal_grader_seconds=2400, max_heldout_grader_seconds=2400,
                config=item['config'], config_sha256=item['config_sha256'], selection=item,
                pool_index=str(Path(index).resolve()), pool_sha256=sha(index),
                profiles={key:str(Path(folder).resolve()) for key,folder in profiles.items()},
                producer_sources={n:sha(ROOT/n) for n in PRODUCERS},
                source_files={n:sha(ROOT/n) for n in sorted(consumer.required_sources(item['domain']))},
                prompts={'bridge.sv':consumer.native.prompt('bridge.sv')}, trials=[trial])


def authorize(plan):
    trial, = plan['trials']
    if plan != prepare(plan['pool_index'], plan['profiles'], trial['task_id'], trial,
                       trial['trial_id'], plan['max_output_tokens']):
        raise ValueError('Unmatched plan or provenance')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('index')
    parser.add_argument('profiles', help='Local JSON mapping of domain to SDK evidence directory')
    args = parser.parse_args()
    print(json.dumps(query(args.index, read(args.profiles)), indent=2))

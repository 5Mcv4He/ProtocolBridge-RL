"""Challenge the independent submission path without using a model or a control mux."""
import argparse
import json
import re
from pathlib import Path

from environment.ahb_router_session_audit_v1 import replay, SOURCES
from environment.ahb_router_backend_v1 import Backend, ROOT, read, require, save, sha
from environment.package_session import Session

FILES = SOURCES + ['environment/ahb_router_session_audit_v1.py',
                   'environment/ahb_router_classification_v1.py']
# Label, expected classification, expected number of scenarios to first failure.
CASES = [
    ('empty', 'invalid_submission', 0),
    ('missing_entry', 'infrastructure_error', 0),
    ('syntax', 'compile_error', 0),
    ('cross_target_read', 'transaction_functional_error', 1),
    ('wrong_response_source', 'protocol_timing_error', 1),
    ('reissue_committed_reset', 'protocol_timing_error', 5),
]


def setup(session, config):
    session = Path(session).resolve()
    reviewed = replay(session, config)
    p = Path(read(session/'freeze.json')['controls'])/'package'
    iv = read(session/'inputs.json')
    b = Backend(p, sha(p/'manifest.json'), config, iv['inputs'], iv['seeds'])
    require(len(b.contract['windows']) == 3, 'Exercise maximum target count')
    sources = {n: (p/'controls'/(n+'.sv')).read_bytes() for n, _, _ in CASES[3:]}
    sources['empty'] = b''
    sources['missing_entry'] = (p/'controls/reference_direct.sv').read_bytes()
    initial = (p/'workspace/bridge.sv').read_bytes()
    require(initial.count(b'hreadyout=1;') == 1, 'Syntax mutation no longer applies')
    sources['syntax'] = initial.replace(b'hreadyout=1;', b'hreadyout=;')
    plan = dict(schema='routed-classification-v1', task_id=reviewed['task_id'],
                session_sha256=sha(session/'result.json'), config_sha256=sha(config),
                sources={n: sha(ROOT/n) for n in FILES}, input_sha256=b.input_sha256['public'],
                cases=[list(x) for x in CASES], models=0, max_compiles=4, max_simulations=44,
                concurrency=1, stop='Stop at first mismatch. Never replace a started call.')
    return plan, b, sources


def missing_config(b):
    return dict(b.cfg, eda_env_script=b.cfg['remote_root'] + '/.absent-entry-for-qualification')


def verify(out, b, name, category, count, content):
    q = out/name
    source = q/'source.sv'
    require(source.read_bytes() == content, 'Control source mismatch')
    row = dict(name=name, category=category, source_sha256=sha(source), simulations=count,
               reward=None if name in ('empty', 'missing_entry') else 0)
    if name == 'missing_entry':
        obs = read(q/'session/trace.json')
        require(read(q/'fault.json') == missing_config(b) and len(obs) == 1 and
                obs[0]['action'] == {'tool':'test'} and obs[0]['executed'] is True and
                obs[0]['observation'] == dict(status='ENV_ERROR', category=category,
                    source_sha256=sha(source), remaining_test_calls=1) and
                read(q/'session/internal-error-01.json') == dict(exception_type='RuntimeError') and
                (q/'session/public-01/candidate.sv').read_bytes() == content and
                not list(q.rglob('deployment.json')), 'Environment fault was not contained')
        return row
    d = q/'grade'
    r = read(d/'result.json')
    require((d/'candidate.sv').read_bytes() == content and r['source_sha256'] == sha(source)
            and r['category'] == category and r['reward'] == row['reward'], 'Unexpected classification')
    if name == 'empty':
        require(not (d/'deployment.json').exists() and r['reason'] == 'empty_or_oversized',
                'Invalid artifact reached deployment')
        return row
    a = b.replay(d, 'public')
    require(r == dict(read(d/'evidence/grade/result.json'), audit=a, evidence_sha256=sha(d/'evidence.tgz'),
                      package_manifest_sha256=b.manifest_sha256, input_sha256=b.input_sha256['public']),
            'Changed local outcome')
    require(len(r['runs']) == count and (r['compile']['exit_code'] == 0) == bool(count)
            and all(x['execution']['exit_code'] == 0 for x in r['runs']), 'Missing functional witness')
    if count:
        expected = {'cross_target_read':'AHB read data mismatch',
                    'wrong_response_source':'APB access continuity or stability',
                    'reissue_committed_reset':'Reset failed to cancel interface state'}[name]
        log = (d/'evidence/grade'/(r['runs'][-1]['label']+'.log')).read_text(errors='replace')
        witness = re.findall(r'^UVM_ERROR[^\n]*\[PB_(?:FUNCTION|TIMING)\]\s*([^\n]+)', log, re.M)
        require(witness == [expected], 'Unexpected functional witness')
        row['witness'] = expected
    return dict(row, archive_sha256=r['evidence_sha256'], compile_seconds=r['compile']['wall_seconds'],
                simulation_seconds=sum(x['execution']['wall_seconds'] for x in r['runs']),
                last_scenario=r['runs'][-1]['label'] if count else None)


def check(session, config, out, execute=False):
    out = Path(out).resolve()
    plan, b, sources = setup(session, config)
    if execute:
        out.mkdir(parents=True, exist_ok=False)
        save(out/'plan.json', plan)
    require(read(out/'plan.json') == plan, 'Classification source or input drift')
    rows = []
    for name, category, count in CASES:
        q = out/name
        if execute:
            require(all(sha(ROOT/k) == v for k,v in plan['sources'].items()), 'Source drift')
            q.mkdir()
            src = q/'source.sv'
            src.write_bytes(sources[name])
            if name == 'missing_entry':
                # Deliberately absent file in a private deployment copy, no EDA command launched.
                save(q/'fault.json', missing_config(b))
                bad = Backend(b.package, b.manifest_sha256, q/'fault.json', b.inputs, b.seeds)
                (q/'bridge.sv').write_bytes(src.read_bytes())
                Session(b.task, q, q/'session', bad.grade, 20, 2).handle(dict(tool='test'))
            else:
                b.grade(src, q/'grade', 'public')
        rows.append(verify(out, b, name, category, count, sources[name]))
        if execute:
            print(json.dumps(rows[-1]), flush=True)
            save(out/'progress.json', rows)
    result = dict(schema='routed-classification-review-v1', plan_sha256=sha(out/'plan.json'),
                  task_id=b.contract['task_id'], sources=plan['sources'], rows=rows, model_calls=0)
    if execute:
        save(out/'review.json', result)
    require(read(out/'review.json') == result and read(out/'progress.json') == rows, 'Review changed')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for key in ('session','config','out'):
        parser.add_argument(key)
    parser.add_argument('--execute', action='store_true', help='New classification run, otherwise offline audit')
    print(json.dumps(check(**vars(parser.parse_args())), indent=2))

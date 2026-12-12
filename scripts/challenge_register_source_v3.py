"""Challenge copies of a real completed gate study; never changes original evidence."""
import argparse
import json
import shutil
import tarfile
import tempfile
from pathlib import Path
from unittest.mock import patch
from environment.register_source_acceptance_v3 import audit, audit_session
from environment.register_backend_v3 import sha, read, save


def reseal(root, case):
    """Update outer hashes/summary to challenge semantic checks, not stale hashes."""
    d = root/case
    with tarfile.open(d/'evidence.tgz') as tar:
        names = [(x.name, x.isdir()) for x in tar]
    with tarfile.open(d/'evidence.tgz', 'w:gz') as tar:
        for name, isdir in names:
            if (d/'evidence'/name).exists():
                tar.add(d/'evidence'/name, arcname=name, recursive=False)
    r = read(d/'result.json'); r['evidence_sha256'] = sha(d/'evidence.tgz'); save(d/'result.json', r)
    progress = read(root/'progress.json')
    for row in progress:
        if row['name'] == case: row['result'] = r
    save(root/'progress.json', progress)
    result = read(root/'result.json'); result['rows'] = progress; save(root/'result.json', result)


def run(package, config, original):
    checks = []
    with patch('environment.frozen_eda_job_v1.Transport.remote', side_effect=AssertionError('Offline audit contacted remote')):
        baseline = audit(package, config, original)
        for name in ('candidate', 'verdict', 'source_gate', 'missing_checker', 'invalid_executed'):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)/'copy'; shutil.copytree(original, root)
                d = root/'split'
                if name == 'candidate':
                    (d/'evidence/grade/candidate.sv').write_text('module wrong;endmodule\n')
                elif name == 'verdict':
                    r = read(d/'evidence/grade/result.json'); r['reward'] = 0
                    save(d/'evidence/grade/result.json', r)
                    r = read(d/'result.json'); r['reward'] = 0; save(d/'result.json', r)
                elif name == 'source_gate':
                    for p in (d/'result.json', d/'evidence/grade/result.json'):
                        r = read(p); r['interface_parser_sha256'] = '0'*64; save(p, r)
                elif name == 'missing_checker':
                    (d/'evidence/grade/tb.sv').unlink()
                else:
                    save(root/'wrong-width/deployment.json', {})
                if name != 'invalid_executed': reseal(root, 'split')
                try: audit(package, config, root)
                except ValueError as exc:
                    checks.append(dict(name=name, rejected=True, category=type(exc).__name__, reason=str(exc)))
                else: raise AssertionError('Accepted altered evidence: '+name)
    return dict(schema='register-source-evidence-challenges-v3', passed=True, checks=checks,
                source_audit_sha256=baseline['audit_source_sha256'], challenge_source_sha256=sha(__file__),
                original_result_sha256=baseline['result_sha256'], model_calls=0, eda_calls=0,
                scope='Actual completed record copies; no original source, reward or evidence changed.')


def session(package, config, original):
    checks=[]
    with patch('environment.frozen_eda_job_v1.Transport.remote', side_effect=AssertionError('Offline audit contacted remote')):
        baseline=audit_session(package,config,original)
        for name in ('old_feedback_identity','public_feedback_leak','extra_test_execution','terminal_reward'):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)/'copy';shutil.copytree(original,root)
                p=root/'session/trace.json';trace=read(p)
                if name=='old_feedback_identity':
                    trace[2]['observation']['source_sha256']=trace[4]['observation']['source_sha256']
                elif name=='public_feedback_leak':
                    trace[4]['observation']['private_case']='simulated-private-content'
                elif name=='extra_test_execution':
                    trace[5]['executed']=True
                else:
                    p2=root/'session/terminal/result.json';r=read(p2);r['reward']=0;save(p2,r)
                save(p,trace)
                try:audit_session(package,config,root)
                except ValueError as exc:checks.append(dict(name=name,rejected=True,reason=str(exc)))
                else:raise AssertionError('Accepted altered session: '+name)
    return dict(schema='register-session-evidence-challenges-v3',passed=True,checks=checks,
                source_audit_sha256=baseline['audit_source_sha256'],challenge_source_sha256=sha(__file__),
                original_result_sha256=baseline['result_sha256'],model_calls=0,eda_calls=0,
                scope='Copies of actual deterministic Session; does not qualify native SDK.')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for n in ('package', 'config', 'directory', 'out'): p.add_argument(n)
    p.add_argument('--session',action='store_true')
    a = p.parse_args(); r = (session if a.session else run)(a.package, a.config, a.directory)
    with Path(a.out).open('x') as f: json.dump(r, f, indent=2); f.write('\n')
    print(json.dumps(dict(passed=r['passed'], rejected=len(r['checks']), eda_calls=0)))

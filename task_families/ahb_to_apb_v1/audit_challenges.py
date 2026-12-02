"""Offline integrity challenges against a real, complete successful grade.

Mutations affect temporary copies, never the original evidence or its reward.
This checks audit failure paths; it is not another RTL simulation.
"""
import argparse
import json
import shutil
import tempfile
from pathlib import Path
from .grade import sha
from .grade_audit import audit


def run(evidence):
    evidence = Path(evidence)
    read = lambda p: json.loads(Path(p).read_text())
    contract, value = read(evidence/'contract.json'), read(evidence/'input.json')
    h = sha(evidence/'candidate.sv')
    baseline = audit(evidence, contract, value, h)
    if baseline['reward'] != 1:
        raise ValueError('A complete successful baseline is required')

    def remove_run(p, r):
        r['runs'].pop()

    def duplicate_run(p, r):
        r['runs'][1] = r['runs'][0]

    def alter_checker(p, r):
        f = p/'tb.sv'
        f.write_text(f.read_text()+'\n// modified checker\n')
        r['inputs']['tb.sv'] = sha(f)

    def missing_wait_activity(p, r):
        row = r['runs'][0]; f = p/(row['label']+'.log')
        text = f.read_text()
        if 'mask=ff' not in text:
            raise ValueError('No real wait coverage marker')
        f.write_text(text.replace('mask=ff', 'mask=7f'))
        row['execution']['log_sha256'] = sha(f)

    def omit_dependency(p, r):
        del r['sources']['grade_results.py']

    def false_terminal_reward(p, r):
        r['reward'] = 0

    def changed_candidate(p, r):
        f = p/'candidate.sv'; f.write_text(f.read_text()+'\n')

    mutations = (remove_run, duplicate_run, alter_checker, missing_wait_activity,
                 omit_dependency, false_terminal_reward, changed_candidate)
    checks = []
    for mutation in mutations:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'copy'
            shutil.copytree(evidence, p, ignore=shutil.ignore_patterns('build'))
            r = read(p/'result.json'); mutation(p, r)
            (p/'result.json').write_text(json.dumps(r))
            try:
                audit(p, contract, value, h)
            except ValueError as error:
                checks.append(dict(name=mutation.__name__, rejected=True, reason=str(error)))
            else:
                checks.append(dict(name=mutation.__name__, rejected=False))
    return dict(schema='ahb-grade-audit-challenges-v1', baseline_result_sha256=sha(evidence/'result.json'),
                baseline=baseline, checks=checks, passed=all(c['rejected'] for c in checks),
                additional_eda_calls=0, original_evidence_modified=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence'); parser.add_argument('out')
    args = parser.parse_args(); result = run(args.evidence)
    with Path(args.out).open('x') as f:
        json.dump(result, f, indent=2); f.write('\n')
    raise SystemExit(0 if result['passed'] else 1)

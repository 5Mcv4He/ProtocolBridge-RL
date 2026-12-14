"""Mutate copies of actual Session evidence, never the original run."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

from environment.ahb_router_session_audit_v1 import replay
from environment.frozen_eda_job_v1 import save,sha


def challenge(directory,config):
    d=Path(directory)
    summary=replay(d,config)
    failures={}

    def attempt(label,relative,change):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'session-copy'
            shutil.copytree(d,target)
            path=target/relative
            record=json.loads(path.read_text())
            change(record)
            save(path,record)
            try:
                replay(target,config)
            except ValueError as exc:
                failures[label]=str(exc)
            else:
                raise ValueError('Accepted changed evidence: '+label)

    trace='session/trace.json'
    attempt('wrong_public_candidate',trace,
            lambda r:r[8]['observation'].update(source_sha256=r[6]['observation']['source_sha256']))
    attempt('private_feedback',trace,lambda r:r[8]['observation'].update(extra='not public'))
    attempt('submitted_after_closure',trace,lambda r:r.append(r[7]))
    attempt('incomplete_budget','budget-session/trace.json',lambda r:r.pop())
    attempt('swapped_role','session/terminal/deployment.json',
            lambda r:r['request']['identity'].update(role='heldout'))
    attempt('removed_reset','heldout/evidence/grade/result.json',lambda r:r['runs'].pop())
    attempt('altered_reward','session/public-07/result.json',lambda r:r.update(reward=1))
    return dict(schema='routed-session-challenges-v1',trace=summary['trace_sha256'],
                script_sha256=sha(__file__),rejected=failures)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory')
    parser.add_argument('config')
    print(json.dumps(challenge(**vars(parser.parse_args())),indent=2))

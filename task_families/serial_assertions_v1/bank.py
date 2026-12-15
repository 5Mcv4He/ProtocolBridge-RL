"""Compile the actual bounded assertion body against frozen serial boundary samples."""
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from environment.activity_feedback_v1 import ShortJob
from environment.ahb_banked_admission_v1 import archive_check
from environment.frozen_eda_job_v1 import save
from task_families.diagnostics_v3.pool import ROOT, read, require, sha
from task_families.register_probes_v1.bank import FILES, JOB
from .property import audit, parse, render, schedule


def sources():
    return {n: sha(ROOT/n) for n in (*FILES, 'environment/activity_feedback_v1.py',
            'environment/frozen_eda_job_v1.py', 'task_families/serial_assertions_v1/property.py',
            'task_families/serial_assertions_v1/bank.py')}


class Grader:
    def __init__(self, config, bank, kind):
        self.transport = ShortJob(config)
        self.goal = kind
        self.bank = bank
        self.hashes = sources()
        require(set(bank) == {'public', 'terminal', 'heldout'}, 'Incomplete roles')
        require(len({r['evidence'] for r in bank.values()}) == 3, 'Reuse of captures')
        for r in bank.values():
            parity = int(kind == 'odd')
            require(all((bin(v).count('1') + p) % 2 == parity for _, v, p in r['frames'])
                    and {p for _, _, p in r['frames']} == {0, 1}, 'Insufficient parity coverage')

    def build(self, raw, role):
        require(self.hashes == sources(), 'Changed grading path')
        cfg = {k: self.transport.cfg[k] for k in ('eda_env_script', 'environment_entry_sha256')}
        files = {n: (ROOT/n).read_bytes() for n in FILES}
        record = self.bank[role]
        rows, _, _ = schedule(record['frames'], self.goal)
        files.update({'candidate.sv': raw, 'bank.sv': render(parse(raw), rows),
                      'config.json': json.dumps(cfg, sort_keys=True).encode()})
        identity = dict(goal=self.goal, role=role, capture=record['evidence'], sources=self.hashes,
                        source_sha256=sha256(raw).hexdigest(), input_sha256=sha256(files['bank.sv']).hexdigest())
        return files, identity

    def verify(self, out, role, raw):
        files, identity = self.build(raw, role)
        root = out/'evidence'
        req = read(root/'request.json')
        require(req == read(out/'deployment.json')['request'] and req['identity'] == identity
                and req['module'] == JOB and req['args'] == []
                and req['files'] == {k: sha256(v).hexdigest() for k, v in files.items()}
                and all((root/n).read_bytes() == v for n, v in files.items())
                and archive_check(out) == {str(f.relative_to(root)) for f in root.rglob('*') if f.is_file()}
                and read(out/'job.json')['exit_code'] == 0, 'Execution mismatch')
        run = read(root/'grade/run.json')
        log = (root/'grade/simulation.log').read_text()
        vcs = self.transport.cfg['toolchain']['vcs']+'_Full64'
        require(run['compile_exit'] == run['simulation_exit'] == 0 and
                re.findall(r'Compiler version (\S+); Runtime version (\S+);', log) == [(vcs, vcs)],
                'Tool failure')
        return dict(audit(log, self.bank[role]['frames'], self.goal), **run, vcs=vcs,
                    evidence_sha256=sha(out/'evidence.tgz'), capture=identity['capture'])

    def grade(self, source, out, role):
        start = time.monotonic()
        out = Path(out)
        out.mkdir(parents=True)
        raw = Path(source).read_bytes()
        (out/'candidate.sv').write_bytes(raw)
        result = dict(schema='serial-property-v1', evaluation_role=role, source_sha256=sha256(raw).hexdigest(),
                      goal=self.goal, reward=None, category='invalid_submission', verification_complete=False)
        try:
            parse(raw)
        except ValueError:
            save(out/'result.json', result)
            return result
        files, identity = self.build(raw, role)
        self.transport.launch(files, JOB, [], out, identity)
        self.transport.collect(out, [*files, 'grade'], identity)
        result.update(self.verify(out, role, raw))
        require(sha(source) == result['source_sha256'], 'Changed candidate')
        result.update(wall_seconds=time.monotonic()-start)
        save(out/'result.json', result)
        return result


def replay(grader, path, role, digest):
    record = read(path/'result.json')
    src = path/'candidate.sv'
    require(record['source_sha256'] == digest == sha(src) and record['evaluation_role'] == role
            and record['schema'] == 'serial-property-v1' and record['goal'] == grader.goal, 'Wrong property')
    try:
        parse(src.read_bytes())
    except ValueError:
        require(record['category'] == 'invalid_submission' and not record['verification_complete']
                and record['reward'] is None and not (path/'deployment.json').exists(), 'Invalid credit')
        return record
    actual = grader.verify(path, role, src.read_bytes())
    require(all(record[k] == v for k, v in actual.items()), 'Changed property verdict')
    return record

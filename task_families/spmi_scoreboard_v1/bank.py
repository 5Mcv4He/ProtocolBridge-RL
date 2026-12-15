"""Fresh VCS replay per proposed slot and alarm function."""
from hashlib import sha256
import json
from pathlib import Path
import time

from environment.activity_feedback_v1 import ShortJob
from environment.ahb_admission_v1 import write_new
from task_families.diagnostics_v3.pool import ROOT, read, require, sha
from task_families.serial_assertions_v1.captures import check, token, ROLES
from task_families.register_probes_v1.bank import FILES, JOB
from .score import audit, parse, render, schedule

GOAL = 'extended_readback'
DIR = 'task_families/spmi_scoreboard_v1/'


def dependencies():
    return {n:sha(ROOT/n) for n in (*FILES, DIR+'bank.py', DIR+'tb.sv.in', DIR+'score.py',
            'environment/activity_feedback_v1.py','environment/frozen_eda_job_v1.py',
            'task_families/serial_assertions_v1/captures.py','environment/ahb_banked_admission_v1.py',
            'verification_resources/spmi_capture_v1/readback.py')}


class Grader:
    goal = GOAL

    def __init__(self, config, bank, receipts):
        self.transport = ShortJob(config)
        self.sources = dependencies()
        self.bank = bank
        self.receipts = receipts
        require(set(bank)==set(receipts)==set(ROLES) and
                len({r['archive'] for r in receipts.values()})==len({r['ledger_sha256'] for r in receipts.values()})==3,
                'Missing independent acquisitions')
        for role in ROLES:
            require(token(bank[role])==receipts[role]['ledger_sha256'], 'Changed byte ledger')

    def build(self, raw, role):
        require(dependencies()==self.sources and token(self.bank[role])==self.receipts[role]['ledger_sha256'],
                'Changed replay inputs')
        events = schedule(self.bank[role])
        code, vectors = render(raw,events)
        files = {n:(ROOT/n).read_bytes() for n in FILES}
        config = {n:self.transport.cfg[n] for n in ('eda_env_script','environment_entry_sha256')}
        files.update({'bank.sv':code, 'candidate.sv':raw, 'drive.hex':vectors,
                      'config.json':json.dumps(config,sort_keys=True).encode()})
        identity = dict(role=role, goal=GOAL, sources=self.sources, capture=self.receipts[role]['archive'],
                        files={k:sha256(v).hexdigest() for k,v in files.items()})
        return events, files, identity

    def verify(self, raw, role, path):
        events, files, identity = self.build(raw,role)
        root, run = check(path,JOB,files)
        require(read(root/'request.json')['identity']==identity
                and all((root/n).read_bytes()==v for n,v in files.items()), 'Unbound execution')
        return dict(audit((root/'grade/simulation.log').read_text(),events), **run, capture=identity['capture'])

    def grade(self, source, out, role):
        start = time.monotonic()
        out = Path(out)
        out.mkdir(parents=True)
        raw = Path(source).read_bytes()
        (out/'candidate.sv').write_bytes(raw)
        result = dict(schema='readback-check-v1',source_sha256=sha256(raw).hexdigest(),goal=GOAL,
                      evaluation_role=role,verification_complete=False,category='invalid_submission',reward=None)
        try:
            parse(raw)
        except ValueError:
            pass
        else:
            _,files,identity = self.build(raw,role)
            self.transport.launch(files,JOB,[],out,identity)
            self.transport.collect(out,[*files,'grade'],identity)
            result.update(self.verify(raw,role,out),wall_seconds=time.monotonic()-start)
        require(sha(source)==result['source_sha256'], 'Changed checker')
        write_new(out/'result.json',result)
        return result


def replay(grader,path,role,digest):
    row = read(path/'result.json')
    file = path/'candidate.sv'
    require(row['source_sha256']==sha(file)==digest and row['goal']==GOAL and row['schema']=='readback-check-v1'
            and row['evaluation_role']==role, 'Wrong replay')
    try:
        parse(file.read_bytes())
    except ValueError:
        require(row['reward'] is None and not row['verification_complete'] and row['category']=='invalid_submission'
                and not (path/'deployment.json').exists(), 'Malformed submission accepted')
    else:
        require(grader.verify(file.read_bytes(),role,path).items()<=row.items(), 'Different readback verdict')
    return row

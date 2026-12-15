"""Run submitted cross-domain probes against fixed verified RTL. No submitted code executes."""
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from environment.frozen_eda_job_v1 import Transport, sha, save
from task_families.register_faults_v1 import ROOT, read
from task_families.register_probes_v1.bank import JOB, FILES
from .objects import parse, controls, LEGAL, rtl
from .bench import render
from .oracle import audit, validate, reserve

ROLES = ('public','terminal','heldout')


def sources(c):
    names = [*FILES, 'environment/frozen_eda_job_v1.py',
             'task_families/register_faults_v1.py','task_families/register_probes_v1/bank.py',
             'task_families/register_probes_v1/oracle.py']
    for family in ('apb_register_v1','ahb_to_apb_v1','diagnostics_v1'):
        files = ('objects','oracle','bank','bench') if family=='diagnostics_v1' else ('contract','generate')
        names.extend('task_families/%s/%s.py'%(family,k) for k in files)
    if 'depth' in c:
        base = 'tasks/'+c['task_id']+'/'
        names.extend(base+n for n in ('generation.json','reference.sv','alternate.sv'))
        names.extend(base+'controls/'+k+'.sv' for k in controls(c))
    return {n:sha(ROOT/n) for n in names}


def implementations(c):
    return {k:sha256(rtl(c,k).encode()).hexdigest() for k in LEGAL+controls(c)}


class Grader:
    def __init__(self, c, goal, config, selector):
        validate(c,goal)
        self.c = c
        self.goal = goal
        self.transport = Transport(config)
        self.sources = sources(c)
        self.selector = selector

    def bank(self, rows, role):
        extra = reserve(self.c,rows,self.selector)[0] if role=='heldout' else None
        return render(self.c,rows,role,extra)

    def grade(self, source, out, role):
        if role not in ROLES:
            raise ValueError('Wrong evaluation role')
        out = Path(out)
        out.mkdir(parents=True,exist_ok=False)
        start = time.monotonic()
        raw = Path(source).read_bytes()
        digest = sha256(raw).hexdigest()
        (out/'candidate.json').write_bytes(raw)
        result = dict(schema='diagnostic-grade-v1',goal=self.goal,source_sha256=digest,
                      evaluation_role=role,grader_sha256=sha(__file__),
                      verification_complete=False,category='invalid_submission',reward=None)
        try:
            rows = parse(self.c,raw)
        except ValueError:
            save(out/'result.json',result)
            return result
        cfg = self.transport.cfg
        config = {k:cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
        files = {name:(ROOT/name).read_bytes() for name in FILES}
        files.update({'candidate.json':raw,'bank.sv':self.bank(rows,role),
                      'config.json':json.dumps(config,sort_keys=True).encode()})
        identity = dict(base_task_id=self.c["task_id"],goal=self.goal,role=role,source_sha256=digest,sources=self.sources,
                        input_sha256=sha256(files['bank.sv']).hexdigest())
        if any(sha(ROOT/n)!=h for n,h in self.sources.items()):
            raise ValueError('Changed build sources')
        request = self.transport.launch(files,JOB,[],out,identity)
        evidence,state,archive = self.transport.collect(out,[*files,'grade'],identity)
        if (state['exit_code'] != 0 or read(evidence/'request.json') != request
                or any((evidence/n).read_bytes()!=data for n,data in files.items())
                or sha(source)!=digest or any(sha(ROOT/n)!=h for n,h in self.sources.items())):
            raise RuntimeError('Unreliable execution')
        result.update(self.verify(evidence,rows,role))
        result.update(wall_seconds=time.monotonic()-start,evidence_sha256=archive,
                      input_sha256=identity['input_sha256'])
        save(out/'result.json',result)
        return result

    def verify(self, evidence, rows, role):
        folder = evidence/'grade'
        run = read(folder/'run.json')
        log = (folder/'simulation.log').read_text()
        versions = re.findall(r'Compiler version (\S+); Runtime version (\S+);', log)
        if (run['compile_exit'] or run['simulation_exit'] or len(versions)!=1
                or any(v.removesuffix('_Full64')!=self.transport.cfg['toolchain']['vcs'] for v in versions[0])
                or (evidence/'bank.sv').read_bytes()!=self.bank(rows,role)):
            raise RuntimeError('Unqualified simulation')
        return dict(audit(self.c,self.goal,rows,log,self.selector if role=='heldout' else None),**run,vcs=versions[0][0])

"""Run submitted APB probes against fixed verified RTL. No submitted code executes."""
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from environment.frozen_eda_job_v1 import Transport, sha, save
from task_families.register_faults_v1 import ORIGINAL, ROOT, read, produce
from .oracle import parse, audit, GOALS, ROLES, DEVICES

HERE = Path(__file__).parent
ALTERNATE = 'c2c78ab78433aee7d35304dd8f75ed36d7de43d95bf46819b888170cc622e91c'
PARENT = 'experiments/rollout-calibration-v2/mixed/exchange/rc2-p3-00/artifacts/'+ORIGINAL+'.sv'
OTHER = 'experiments/semantic-calibration-v1/access/exchange/sc1-a1-00/artifacts/'+ALTERNATE+'.sv'
JOB = 'task_families.register_probes_v1.job'
FILES = ('environment/durable_job.py', JOB.replace('.','/')+'.py')
DEPENDENCIES = FILES + (PARENT,OTHER,'task_families/register_faults_v1.py',
    'environment/frozen_eda_job_v1.py','task_families/register_probes_v1/bank.py',
    'task_families/register_probes_v1/oracle.py','task_families/register_probes_v1/tb.sv.in')


def render(rows, role):
    if sha(ROOT/PARENT) != ORIGINAL or sha(ROOT/OTHER) != ALTERNATE:
        raise ValueError('Unmatched positive controls')
    parent = (ROOT/PARENT).read_bytes()
    parts, instances = [], []
    for i, key in enumerate(DEVICES):
        if i == 0:
            raw = parent
        elif i == 1:
            raw = (ROOT/OTHER).read_bytes()
        else:
            raw = produce(parent,key)
            folder = ROOT/'tasks'/('sc1_'+key+'_v1')
            if raw != (folder/'workspace/bridge.sv').read_bytes():
                raise ValueError('Unmatched mutation')
        text = raw.decode()
        if text.count('module bridge(') != 1:
            raise ValueError('Ambiguous control')
        parts.append(text.replace('module bridge(', 'module dut%d(' % i))
        instances.append('dut%d d%d(clk,rst_n,psel,penable,pwrite,paddr,pwdata,pstrb,'
                         'prdata[%d],pready[%d],pslverr[%d]);' % (i,i,i,i,i))
    vectors = ['probe(%d,4\'h%x,32\'h%08x,4\'h%x,32\'h%08x);' % (n,*row)
               for n,row in enumerate(rows)]
    tb = (HERE/'tb.sv.in').read_text().replace('@INSTANCES@','\n  '.join(instances))
    parts.append(tb.replace('@PROBES@','\n    '.join(vectors)).replace('@ROLE@',str(ROLES.index(role))))
    return '\n'.join(parts).encode()


class Grader:
    def __init__(self, goal, config):
        if goal not in GOALS:
            raise ValueError('Unsupported goal')
        self.goal = goal
        self.transport = Transport(config)
        self.sources = {n:sha(ROOT/n) for n in DEPENDENCIES}

    def grade(self, source, out, role):
        if role not in ROLES:
            raise ValueError('Wrong evaluation role')
        out = Path(out)
        out.mkdir(parents=True,exist_ok=False)
        start = time.monotonic()
        raw = Path(source).read_bytes()
        digest = sha256(raw).hexdigest()
        (out/'candidate.json').write_bytes(raw)
        result = dict(schema='apb-probes-grade-v1',goal=self.goal,source_sha256=digest,
                      evaluation_role=role,grader_sha256=sha(__file__),
                      verification_complete=False,category='invalid_submission',reward=None)
        try:
            rows = parse(raw)
        except ValueError:
            save(out/'result.json',result)
            return result
        cfg = self.transport.cfg
        config = {k:cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
        files = {name:(ROOT/name).read_bytes() for name in FILES}
        files.update({'candidate.json':raw,'bank.sv':render(rows,role),
                      'config.json':json.dumps(config,sort_keys=True).encode()})
        identity = dict(goal=self.goal,role=role,source_sha256=digest,sources=self.sources,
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
                or (evidence/'bank.sv').read_bytes()!=render(rows,role)):
            raise RuntimeError('Unqualified simulation')
        return dict(audit(log,rows,self.goal,role),**run,vcs=versions[0][0])

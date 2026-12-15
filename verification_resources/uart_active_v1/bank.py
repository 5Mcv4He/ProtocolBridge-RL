"""Active UART qualification and bounded receiver coverage. The solver supplies only bytes."""
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from environment.activity_feedback_v1 import ShortJob
from environment.frozen_eda_job_v1 import sha, save
from environment.ahb_banked_admission_v1 import archive_check
from task_families.register_faults_v1 import ROOT, read
from task_families.repair_conditions_v2 import require

DIR = 'verification_resources/uart_active_v1/'
JOB = 'verification_resources.uart_active_v1.job'
FILES = ('environment/durable_job.py', DIR+'job.py', DIR+'tb.sv')
TASK = 'uart_rx_sequence_v1'
GAPS = {'public':24, 'terminal':32, 'heldout':64}
GOAL = 'rx_transition_coverage'


def parse(raw):
    require(len(raw)<=256, 'Oversize')
    try:
        data = json.loads(raw.decode('utf8'))
    except RecursionError as exc:
        raise ValueError('Invalid JSON') from exc
    require(type(data) is list and 1<=len(data)<=8 and
            all(type(x) is int and 0<=x<=255 for x in data), 'Expected one to eight bytes')
    return data


def audit(data, gap, log):
    for severity in ('ERROR','FATAL'):
        require(re.findall(r'^UVM_'+severity+r'.*$', log, re.M)==['UVM_'+severity+' :    0'],
                'Missing or failed UVM summary')
    require(not re.search(r'^(Fatal|Error-|Error:|PB_ERROR)',log,re.M), 'Simulator error')
    rows = [s for s in log.splitlines() if s.startswith('PB_')]
    require(len(rows)==14*len(data)+1 and rows[-1]==f'PB_DONE {len(data)} {gap}', 'Incomplete activity')
    starts, hits = [], [False]*4
    joint = False
    for i, value in enumerate(data):
        frame = rows[14*i:14*i+14]
        start = int(frame[0].split()[1])
        starts.append(start)
        for j,bit in enumerate('0'+format(value,'08b')[::-1]+'1'):
            require(frame[j]==f'PB_BIT {start+16*j} {j} {bit}', 'Unexpected 8N1 pin sample')
        tick = start+145
        x = frame[10].split()
        require(len(x)==8 and x[:2]==['PB_RX',str(tick)] and
                [int(a,16) for a in x[2:4]]==[value,value], 'Wrong receive event')
        require(frame[11:]==[f'PB_WIDE {tick}', f'PB_WIDE {tick+1}', f'PB_STRETCH {tick+2}'],
                'Pulse violation or assertion missing')
        high_to_low = i>0 and data[i-1]>=128>value
        present = i==0 or value!=data[i-1]
        bits = format(value,'08b')
        swapped = int(bits[-1]+bits[1:7]+bits[0],2)
        observed = [int(a,16) for a in x[4:]]
        require(observed==[value%128,swapped,int(present),value^int(high_to_low)], 'Fault model mismatch')
        for k,v in enumerate(observed):
            hits[k] |= v!=(1 if k==2 else value)
        joint |= i>=2 and high_to_low and data[i-2]==data[i-1]
    periods = [b-a for a,b in zip(starts,starts[1:])]
    require(all(n>=160 and n>=145+gap for n in periods), 'Schedule not exercised')
    passed = all(hits) and joint
    return dict(verification_complete=True,frames=len(data),pin_samples=len(data)*10,
                pulse_violations_detected=len(data),periods=periods,hits=hits,joint=joint,
                reward=int(passed),category='pass' if passed else 'missing_activity')


def sources():
    return {n:sha(ROOT/n) for n in (*FILES,DIR+'bank.py','environment/activity_feedback_v1.py',
                                     'environment/frozen_eda_job_v1.py')}


class Grader:
    goal=GOAL

    def __init__(self,config,vip):
        self.transport=ShortJob(config)
        self.vip=Path(vip)
        self.sources=sources()
        self.vip_digest=sha(self.vip)

    def build(self,role,raw):
        require(self.sources==sources() and sha(self.vip)==self.vip_digest,'Changed sources')
        files={n:(ROOT/n).read_bytes() for n in FILES}
        cfg={k:self.transport.cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
        vip=read(self.vip)
        cfg.update({k:vip[k] for k in ('uart_vip_setup_root','uart_uvm_root')})
        files.update({'config.json':json.dumps(dict(cfg,gap=GAPS[role]),sort_keys=True).encode(),
                      'candidate.json':raw})
        identity=dict(base_task_id=TASK,goal=GOAL,role=role,sources=self.sources,
                      source_sha256=sha256(raw).hexdigest(),vip_config_sha256=self.vip_digest)
        return files,identity

    def verify(self,out,role,raw):
        files,identity=self.build(role,raw)
        root=out/'evidence'
        req=read(root/'request.json')
        require(req==read(out/'deployment.json')['request'] and req['identity']==identity
                and req['module']==JOB and req['args']==[]
                and req['files']=={k:sha256(v).hexdigest() for k,v in files.items()}
                and all((root/n).read_bytes()==v for n,v in files.items())
                and archive_check(out)=={str(f.relative_to(root)) for f in root.rglob('*') if f.is_file()}
                and read(out/'job.json')['exit_code']==0,'Execution mismatch')
        run=read(root/'grade/run.json')
        log=(root/'grade/simulation.log').read_text()
        vcs=self.transport.cfg['toolchain']['vcs']+'_Full64'
        require(run['compile_exit']==run['simulation_exit']==0 and
                re.findall(r'Compiler version (\S+); Runtime version (\S+);',log)==[(vcs,vcs)],
                'Unqualified tool run')
        return dict(audit(parse(raw),GAPS[role],log),**run,vcs=vcs,evidence_sha256=sha(out/'evidence.tgz'))

    def grade(self,source,out,role):
        start=time.monotonic()
        out=Path(out)
        out.mkdir(parents=True)
        raw=Path(source).read_bytes()
        (out/'candidate.json').write_bytes(raw)
        files,identity=self.build(role,raw)
        result=dict(schema='uart-active-v1',evaluation_role=role,source_sha256=identity['source_sha256'],
                    goal=GOAL,reward=None,category='invalid_submission',verification_complete=False)
        try:
            parse(raw)
        except ValueError:
            save(out/'result.json',result)
            return result
        self.transport.launch(files,JOB,[],out,identity)
        self.transport.collect(out,[*files,'grade'],identity)
        result.update(self.verify(out,role,raw))
        require(sha(source)==result['source_sha256'],'Changed candidate')
        result.update(wall_seconds=time.monotonic()-start)
        save(out/'result.json',result)
        return result

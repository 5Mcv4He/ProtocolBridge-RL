"""Exercise post-handshake pin independence on a fixed, restricted bridge skeleton."""
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from environment.activity_feedback_v1 import ShortJob
from environment.ahb_admission_v1 import write_new
from task_families.serial_assertions_v1.captures import check
from task_families.register_probes_v1.bank import FILES, JOB
from .source import ROOT, fixture, allowed, require, read, sha

DIR = 'task_families/legacy_repair_v1/'
TEMPLATE = ROOT/DIR/'handoff.sv.in'


def dependencies():
    return {n:sha(ROOT/n) for n in (*FILES,DIR+'source.py',DIR+'handoff.py',DIR+'handoff.sv.in',
            'task_families/serial_assertions_v1/captures.py','environment/activity_feedback_v1.py',
            'environment/frozen_eda_job_v1.py','environment/ahb_banked_admission_v1.py')}


def variants(seeds):
    require(set(seeds)=={'public','terminal','heldout'} and len(set(seeds.values()))==3,'Missing input')
    return {role:(seed%16, mask) for (role,mask) in (('public',15),('terminal',5),('heldout',10))
            for seed in (seeds[role],)}


def inspect(log, shift, mask):
    lines = [s.split() for s in log.splitlines() if s.startswith('PB_')]
    require(not re.search(r'^(?:Error-|Fatal)',log,re.M) and len(lines)==48*7+1
            and lines[-1]==['PB_DONE','48'], 'Incomplete strobe handoffs')
    differences = 0
    for n in range(48):
        a,w,setup,wait1,wait2,access,resp = lines[7*n:7*n+7]
        if a[0]=='PB_W':
            a,w = w,a
        require(a[:2]==['PB_A',str(n)] and w[:2]==['PB_W',str(n)] and
                setup[:2]==['PB_SETUP',str(n)] and setup[3:5]==['0','1'] and
                int(setup[2])>max(int(a[2]),int(w[2])) and resp==['PB_B',str(n),'0'],
                'Missing or misplaced activity')
        aw,wd = int(a[2]),int(w[2])
        wanted = (n+shift)%16
        require((aw==wd,aw>wd,aw<wd)[n//16] and int(w[3],16)==wanted
                and int(setup[5],16)==wanted^mask and mask, 'Missing strobe challenge')
        for tag, pins in zip(('PB_WAIT','PB_WAIT','PB_ACCESS'),(wait1,wait2,access)):
            require(pins[:4]==[tag,str(n),'1','1'] and pins[4]==setup[6], 'Unexpected APB behavior')
        differences += int(int(setup[6],16)!=wanted)
    return dict(transfers=48, orders=3, changed_idle_strobes=48, wait_samples=96, mismatches=differences,
                reward=int(differences==0))


def evaluate(raw, config, folder, role, seeds, *, launch=False):
    require(allowed('bad_strobe',raw),'Unrestricted source')
    tr = ShortJob(config)
    cfg = {n:tr.cfg[n] for n in ('eda_env_script','environment_entry_sha256')}
    shift,mask = variants(seeds)[role]
    tb = TEMPLATE.read_text().replace('@SHIFT@',str(shift)).replace('@MASK@',str(mask))
    files = {n:(ROOT/n).read_bytes() for n in FILES}
    files.update({'bank.sv':raw+b'\n'+tb.encode(),'candidate.sv':raw,
                  'config.json':json.dumps(cfg,sort_keys=True).encode()})
    identity = dict(role=role, inputs={n:sha256(v).hexdigest() for n,v in files.items()},sources=dependencies())
    if launch:
        folder.mkdir(parents=True)
        tr.launch(files,JOB,[],folder,identity)
        tr.collect(folder,[*files,'grade'],identity)
    root, job = check(folder,JOB,files)
    require(read(root/'request.json')['identity']==identity and
            all((root/n).read_bytes()==v for n,v in files.items()),'Changed candidate or challenge')
    return dict(job,**inspect((root/'grade/simulation.log').read_text(),shift,mask),
                source=identity['inputs']['candidate.sv'],bench=identity['inputs']['bank.sv'],role=role)


def sources():
    initial = fixture('bad_strobe')
    for key,rhs in [('reference','strb_buf'),('live','s_wstrb'),('stale','pstrb')]+[
            ('constant_'+str(i),"4'h%x"%i) for i in range(16)]:
        yield key,initial.replace("pstrb<=4'hf;",f'pstrb<={rhs};').encode()


def controls():
    for name,body in sources():
        for role in (('public','terminal','heldout') if name=='reference' else ('terminal',)):
            yield name,body,role,{'reference':0,'live':48,'stale':45}.get(name,45)


def qualify(plan, jobs):
    require(plan['sources']==dependencies() and len(jobs)==len(list(controls())), 'Incomplete matrix')
    for j,(label,body,role,count) in zip(jobs,controls()):
        require(j['source']==sha256(body).hexdigest() and j['role']==role and j['mismatches']==count
                and j['compile_exit']==j['simulation_exit']==0 and j['transfers']==j['changed_idle_strobes']==48
                and j['orders']==3 and j['wait_samples']==96 and j['reward']==int(label=='reference'),
                'Different effect for '+label)
    require(len({j['archive'] for j in jobs})==len(jobs),'Repeated execution')

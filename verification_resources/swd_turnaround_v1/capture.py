"""Read back target OE on all 39 sample positions from Park through the return gap."""
from hashlib import sha256
from pathlib import Path
import json
import re

from environment.activity_feedback_v1 import ShortJob
from task_families.serial_assertions_v1.captures import check
from task_families.diagnostics_v3.pool import HOME as PREVIOUS, ROOT, read, sha, require
from verification_resources.swd_read import qualification
from verifier.swd_read.campaign import interpret
from verifier.swd_read.corpus import corpus

MODULE = 'verification_resources.swd_turnaround_v1.job'
HOME = PREVIOUS.parent/'activity-v4'
PLAN = HOME/'swd-capture-plan.json'
PROOF = HOME/'swd-capture.json'
TB = ROOT/'verifier/swd_read/tb.sv'
RTL = ROOT/'tasks/swd_read_v1/reference.sv'


def instrument():
    source = TB.read_text()
    sample = '$display("PB_OWN %0d %0d %b %b %b",row,$time,oe,bus.output_en,bus.swd_data);'
    # First mark Park, then the incoming gap, ACK, payload, parity and returning gap.
    point = '@(posedge bus.swd_clk);#100;'
    require(source.count(point)==5 and source.count('#100;value=changed[row];')==1,'Pin monitor changed')
    return source.replace(point,point+sample).replace('#100;value=changed[row];',
              '#100;'+sample+'value=changed[row];').encode()


def payload():
    rows,counts = corpus('public')
    commands = (str(len(rows))+'\n'+''.join('%d %08x %08x\n'%r for r in rows)).encode()
    return commands,counts


def plan(config,transport):
    valid = qualification.check(RTL.parent)
    files = [TB,RTL,Path(__file__).resolve(),Path(__file__).resolve().with_name('job.py'),
             ROOT/qualification.GATE,ROOT/'verifier/swd_read/campaign.py',ROOT/'verifier/swd_read/corpus.py',
             ROOT/'verification_resources/swd_read/qualification.py',ROOT/'environment/durable_job.py',
             ROOT/'task_families/serial_assertions_v1/captures.py',ROOT/'environment/activity_feedback_v1.py',
             ROOT/'environment/frozen_eda_job_v1.py']
    return dict(sources={str(f.relative_to(ROOT)):sha(f) for f in files},parent=valid,
                bench=sha256(instrument()).hexdigest(),commands=sha256(payload()[0]).hexdigest(),
                config=sha(config),transport=sha(transport),window=sha(HOME/'window.json'),
                builds=1,simulations=1,model_starts=0,
                scope='Reuse only the public read corpus. Check OE from Park through both gaps, '
                      'all data and parity bits, timing, VIP response and UVM outcome. No private corpus.')


def decode(log):
    rows,counts = corpus('public')
    verdict = interpret(log,0,counts)
    require(verdict['verification_complete'] and verdict['reward']==1 and 'PB_SWD_MISMATCH' not in log
            and 'PB_SWD_INFRA' not in log,'Invalid host transaction')
    events = [line.split() for line in log.splitlines() if line.startswith('PB_OWN ')]
    require(len(events)==39*len(rows),'Incomplete pin stream')
    packets = []
    for i,(_,word,_) in enumerate(rows):
        packet = []
        for pos,entry in enumerate(events[i*39:i*39+39]):
            _,idx,t,oe,host,level = entry
            require(int(idx)==i and all(v in ('0','1') for v in [oe,host,level]),'Indeterminate pin')
            if pos==0:
                start = int(t)
            require(int(t)-start==(1000*pos-1 if pos else 0),'Unexpected rising-edge spacing')
            require(int(oe)==int(2<=pos<=37) and not (int(oe) and int(host)),'Invalid ownership')
            packet.append((int(oe),int(host),int(level)))
        bits = [b for _,_,b in packet]
        require(bits[0]==1 and bits[2:5]==[1,0,0] and sum(b<<j for j,b in enumerate(bits[5:37]))==word
                and bits[37]==word.bit_count()%2,'Unexpected SWD response')
        packets.append(packet)
    return packets


def execute(config,transport,folder,before=None):
    require(read(PLAN)==plan(config,transport),'Wrong SWD plan')
    tool = ShortJob(transport)
    settings = read(config)
    cfg = {k:settings[k] for k in ('swd_vip_setup_root','swd_uvm_root','eda_env_script')}
    require(cfg['eda_env_script']==tool.cfg['eda_env_script'],'Unmatched setup')
    cfg['environment_entry_sha256'] = tool.cfg['environment_entry_sha256']
    files = {n:(ROOT/n).read_bytes() for n in ['environment/durable_job.py',MODULE.replace('.','/')+'.py']}
    files.update({'tb.sv':instrument(),'commands.txt':payload()[0],'candidate.sv':RTL.read_bytes(),
                  'config.json':json.dumps(cfg,sort_keys=True).encode()})
    identity = dict(plan=sha(PLAN),source=sha(RTL))
    if before and not folder.exists():
        before()
        folder.mkdir()
        tool.launch(files,MODULE,[],folder,identity)
        tool.collect(folder,[*files,'grade'],identity,480)
    root,job = check(folder,MODULE,files)
    require(read(root/'request.json')['identity']==identity and all((root/n).read_bytes()==b for n,b in files.items()),
            'Unbound SWD capture')
    text = (root/'grade/simulation.log').read_text()
    packets = decode(text)
    versions = set(re.findall(r'/swd_svt/(R-[0-9.]+)/',(root/'grade/compile.log').read_text()))
    require(versions=={'R-2020.12'} and re.findall(r'^UVM-([0-9.a-z]+)$',text,re.M)==['1.1d'],
            'Unmatched VIP or UVM')
    pins = json.dumps(packets,separators=(',',':')).encode()
    return dict(job,**identity,vip='R-2020.12',uvm='1.1d',reads=len(packets),samples=39*len(packets),
                turnaround_checks=2*len(packets),pins=sha256(pins).hexdigest()),pins

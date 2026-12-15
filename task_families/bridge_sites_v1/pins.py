"""Check bounded pin traces independently of the legacy SV scoreboard."""
from hashlib import sha256
import json
import re

from environment.activity_feedback_v1 import ShortJob
from task_families.serial_assertions_v1.captures import check, ROLES
from task_families.register_probes_v1.bank import FILES, JOB
from .sites import accepts, DIR, ROOT, sha, require, read

TEMPLATE = ROOT/DIR/'pins.sv.in'


def dependencies():
    return {n:sha(ROOT/n) for n in (*FILES,DIR+'sites.py',DIR+'pins.py',DIR+'pins.sv.in',
        'scripts/legacy_family_v3.py','task_families/serial_assertions_v1/captures.py',
        'environment/activity_feedback_v1.py','environment/frozen_eda_job_v1.py',
        'environment/ahb_banked_admission_v1.py')}


def observe(key, text, phase):
    rows = [s.split() for s in text.splitlines() if s.startswith('PB_')]
    require(not re.search(r'^(?:Error-|Fatal)',text,re.M) and len(rows)==101 and rows[-1][0]=='PB_DONE',
            'Incomplete cycle record')
    aw,wd,b,ar,x,r = [],[],[],[],[],[]
    stalls = misses = bad_credit = 0
    for n,row in enumerate(rows[:-1]):
        tag,cycle,write,read_pins,aa,ra,sel,access,addr,bus,data,response = row
        require(tag=='PB_EDGE' and int(cycle)==n and re.fullmatch('[01]{6}',write)
                and re.fullmatch('[01]{4}',read_pins) and re.fullmatch('[01]{3}',access),'Invalid sample')
        av,ay,wv,wy,bv,by = map(int,write)
        rv,ry,dv,dy = map(int,read_pins)
        enabled,ready,writing = map(int,access)
        if key=='003':
            require(av==(len(aw)<3) and wv==(len(wd)<2) and by==(n>=12+phase)
                    and int(aa,16)==4*len(aw) and not rv,'Changed write stimulus')
            if bv and by:
                b.append(n)
            if av and ay:
                aw.append(n)
                bad_credit += int(len(aw)-len(b)>2)
            if wv and wy:
                wd.append(n)
            stalls += bv and not by
            if int(sel,16) and enabled and ready:
                require(writing,'Unexpected read')
                x.append(n)
            continue
        require(not av and not wv and rv==(len(ar)<9 and (key!='002' or len(ar)==len(r)))
                and dy==((key=='002' or n>=21+phase) and (n+phase)%4<2),'Changed read stimulus')
        if rv and ry:
            i = len(ar)
            lane = (i+phase)%3 if key=='002' else 0
            require(int(ra,16)==4*i+((4096,32768,1073741824)[lane] if key=='002' else 0),
                    'Unexpected address')
            ar.append(lane)
        if int(sel,16) and enabled and ready:
            i = len(x)
            lane = ar[i]
            value = (int(bus,16)>>(32*lane)) & 0xffffffff
            require(not writing and int(sel,16)==1<<lane and int(addr,16)==4*i and
                    value==0x13571000+256*phase+16*i+lane,'Unmatched APB transaction')
            x.append(value)
        if dv:
            require(response=='00' and len(r)<len(x),'Unexpected response')
            misses += int(not re.fullmatch('[0-9a-f]+',data) or int(data,16)!=x[len(r)])
            if dy:
                r.append(n)
            else:
                stalls += 1
    require(list(map(int,rows[-1][1:]))==[len(aw or ar),len(x),len(r)],'Activity mismatch')
    if key=='003':
        # Only charge the bounded vacancy after the first retirement.
        require(len(aw)>=2 and len(wd)==2,'Missing initial offers')
        late = not b or len(aw)<3 or aw[2]-b[0]>16
        incomplete = len(x)!=2 or len(b)!=2
        misses = bad_credit + int(late) + int(incomplete)
        if not misses:
            require(stalls and aw[1]<x[0]<b[0]<=aw[2] and x[1]<b[1],'Missing B stall')
    else:
        require(len(ar)==len(x)==len(r)==9 and len(set(x))==9 and stalls>0,
                'Missing read or backpressure')
    return dict(checked_edges=100, requests=len(aw or ar), completed=len(x), retired=len(b or r),
                stalled_edges=stalls, premature_accepts=bad_credit, violations=misses, reward=int(not misses))


def evaluate(key, raw, config, folder, role, phases, *, launch=False):
    require(accepts(key,raw) and set(phases)==set(ROLES) and len(set(phases.values()))==3
            and all(type(n)is int and 0<=n<12 for n in phases.values()),'Invalid inputs')
    tr = ShortJob(config)
    cfg = {n:tr.cfg[n] for n in ('eda_env_script','environment_entry_sha256')}
    phase = phases[role]
    tb = TEMPLATE.read_text().replace('@KEY@',str(int(key))).replace('@PHASE@',str(phase))
    tb = tb.replace('@PORT@','3' if key=='002' else '1')
    files = {n:(ROOT/n).read_bytes() for n in FILES}
    files.update({'bank.sv':raw+b'\n'+tb.encode(),'candidate.sv':raw,
                  'config.json':json.dumps(cfg,sort_keys=True).encode()})
    identity = dict(role=role, inputs={n:sha256(v).hexdigest() for n,v in files.items()},sources=dependencies())
    if launch:
        folder.mkdir(parents=True)
        tr.launch(files,JOB,[],folder,identity)
        tr.collect(folder,[*files,'grade'],identity)
    root,job = check(folder,JOB,files)
    require(read(root/'request.json')['identity']==identity and
            all((root/n).read_bytes()==v for n,v in files.items()),'Changed executable')
    return dict(job,**observe(key,(root/'grade/simulation.log').read_text(),phase),
                source=identity['inputs']['candidate.sv'],bench=identity['inputs']['bank.sv'],role=role)

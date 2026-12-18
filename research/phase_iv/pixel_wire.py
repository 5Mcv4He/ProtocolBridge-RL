"""A directed physical-frame reference, independent of transaction comparison."""
from pathlib import Path
from hashlib import sha256
import json
import re

from research.phase_ii.audit import require
from .audio_wire import ROOT


def decode(text):
    parsed = re.findall(r'^DOT (\d+) ([01xz]) ([01xz]{5}) ([01xz]{5}) ([0-9a-fxz]+) ([0-9a-fxz]+)$',text,re.M)
    require(len(parsed)==241*196 and re.findall(r'^DOTS (\d+)$',text,re.M)==[str(len(parsed))],
            'Incomplete capture')
    sent = []
    mismatch = []
    unknown = 0
    for i,(index,clk,tx,rx,p,q) in enumerate(parsed):
        line,pos = divmod(i,196)
        active = 3<=line<211 and 10<=pos<186
        ctrl = f'{int(line>=2)}{int(pos>=2)}{int(active)}00'
        require(index==str(i) and clk=='1' and tx==ctrl and tx[1:]==rx[1:],'Timing mismatch')
        unknown += int(rx[0]=='x')
        require(rx[0] in ('x',tx[0]),'Incorrect vertical sync')
        if active:
            src,dst = int(p,16),int(q,16)
            require(max(src,dst)<2**24,'Pixel outside physical width')
            sent.append(src)
            mismatch.append(src^dst)
    require(len(sent)==36608 and len(set(sent))>32000,'Missing pixels')
    return sent,mismatch,unknown


def compare(text):
    scores = [(int(a),int(b)) for a,b in re.findall(r'matches = (\d+), mismatches = (\d+)',text)]
    reports = {}
    for severity in ('ERROR','FATAL'):
        count, = re.findall('^UVM_'+severity+r' *: *(\d+)',text,re.M)
        reports[severity] = int(count)
    return scores,reports


def profile(text):
    words,masks,xs = decode(text)
    scores,reports = compare(text)
    return dict(unknown_vsync=xs,distinct=len(set(words)),pixels=len(words),wrong=sum(bool(k) for k in masks),
                xor=sorted(set(masks)),transaction=[list(p) for p in scores],reports=reports,
                launch=sha256(b''.join(w.to_bytes(3,'big') for w in words)).hexdigest(),
                passed='SvtTestEpilog: Passed' in text,log=sha256(text.encode()).hexdigest())


def audit(rows):
    masks = dict(forward=0,unwired=0,clean=0,low=1,high=1<<23,inside=1<<15,outside=1<<16)
    require(set(rows)==set(masks) and len({r['launch'] for r in rows.values()})==1,
            'Unmatched launch')
    for key,r in rows.items():
        require(r['exit']==[0,0] and len(r['seconds'])==2 and min(r['seconds'])>0
                and all(re.fullmatch('[0-9a-f]{64}',r[k]) for k in
                        ('log','launch','inputs','probe','build')),'Unbound control')
        require(r['wrong']==(36608 if masks[key] else 0) and r['distinct']==36576
                and r['pixels']==36608 and r['xor']==[masks[key]]
                and r['unknown_vsync']==(47236 if key=='unwired' else 0),'Incorrect physical fault')
        detected = key in ('low','inside')
        require(r['transaction']==([[0,1]] if detected else [[1,0]])*2
                and r['passed']==(not detected) and r['reports']==dict(ERROR=0,FATAL=0),
                'Changed comparison')
        if key!='forward':
            require(r['probe']==sha256(Path(__file__).with_name('pixel_probe.sv').read_bytes()).hexdigest(),
                    'Different observation')
    builds = {(r['build'],r['seconds'][0]) for r in rows.values()}
    require(len(builds)==4 and len({r['log'] for r in rows.values()})==7,'Repeated record')
    return dict(physical_runs=len(rows),compared_pixels=36608*len(rows),
                compile_s=round(sum(z[1] for z in builds),3),
                simulation_s=round(sum(r['seconds'][1] for r in rows.values()),3))


if __name__=='__main__':
    print(audit(json.loads((ROOT/'display.json').read_text())))

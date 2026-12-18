"""Decode the observed 16-bit directed subset. No inference from test name."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import json

from research.phase_ii.audit import require

ROOT = Path('experiments/phase-iv')


def transactions(text):
    rows = []
    pins = []
    for line in text.splitlines():
        m = re.fullmatch(r'SCAN (\d+) ([01xz]{9})',line)
        if m:
            require(int(m[1])==len(pins),'index')
            pins.append(m[2])
        field = re.match(r'^  (cmd_type|cmd_length|cmd_ir_tdi|cmd_dr_tdi)\s+\S+\s+\d+\s+(\S+)',line)
        if field:
            k,v = field.groups()
            if k=='cmd_type':
                rows.append(dict(offset=len(pins)))
            require(rows and k not in rows[-1],'report')
            rows[-1][k] = v
    require(re.findall(r'^SCAN_TOTAL (\d+)$',text,re.M)==[str(len(pins))],'truncated')
    require([r['cmd_type'] for r in rows]==['USER_CONTROL','IR','DR','DR','DR','DR']*4,'commands')
    return pins,[r for r in rows if r['cmd_type']!='USER_CONTROL']


def decode(pins,commands):
    for row in pins:
        require(row[:4]==row[5:] and row[4]=='1','connection')
    prior = {'IR':0,'DR':0}
    stats = Counter()
    covered = set()
    for row in commands:
        mode = row['cmd_type']
        prefix = '01100' if mode=='IR' else '0100'
        width = int(row['cmd_length'].removeprefix("'d"))
        word = int(row['cmd_'+mode.lower()+'_tdi'].removeprefix("'h"),16)
        start = row['offset']
        require(width==16 and word<65536,'size')
        n = len(prefix)+width+3
        # During an ordinary shift TDO drives. The other profile returns
        # one bit on the shared wire on every third clock.
        stride = 1 if pins[start+len(prefix)][3] in '01' else 3
        end = start+stride*n
        require(end<=len(pins) and not covered.intersection(range(start,end)),'length')
        covered.update(range(start,end))
        raw = pins[start:end]
        require(all(t[0]=='1' for t in raw),'reset')
        if stride==1:
            bits = [r[1:4] for r in raw]
        else:
            require(all(r[3]=='z' for r in raw),'conflict')
            bits = [(b[1],{'1':'0','0':'1'}.get(a[1],'x'),c[1])
                    for a,b,c in zip(raw[::3],raw[1::3],raw[2::3],strict=True)]
        ctrl,tx,rx = [''.join(x) for x in zip(*bits,strict=True)]
        require(ctrl==prefix+'0'*(width-1)+'1100','state')
        require(tx[len(prefix):-3]==f'{word:016b}'[::-1],'input')
        expected = 'z'*len(prefix)+f'{prior[mode]:016b}'[::-1]+'zzz'
        require(rx==expected,'previous')
        prior[mode] = word
        stats[f'{stride}_{mode}'] += 1
    return dict(counts=dict(stats),edges=len(covered),bits=16*len(commands))


def inspect(log):
    for level in ('ERROR','FATAL'):
        require(re.findall(r'^UVM_'+level+r'\s*:\s*(\d+)',log,re.M)==['0'],'UVM')
    require(log.count('SvtTestEpilog: Passed')==1,'incomplete')
    pins,cmds = transactions(log)
    result = decode(pins,cmds)
    tests = Counter()
    for r in cmds:
        shift = 5 if r['cmd_type']=='IR' else 4
        start = r['offset']
        step = 1 if pins[start+shift][3] in '01' else 3
        for reason,lane in [('state',1),('input',2),('previous',3)]:
            i = start+step*(shift+15)
            if step==3:
                i += {'state':1,'input':0,'previous':2}[reason]
                lane = 1
            alt = pins.copy()
            b = list(alt[i])
            b[lane] = b[lane+5] = str(1-int(b[lane]))
            alt[i] = ''.join(b)
            try:
                decode(alt,cmds)
            except ValueError as exc:
                require(str(exc)==reason,'unrelated rejection')
                tests[reason]+=1
            else:
                raise ValueError('missed defect')
    return dict(result,total=len(pins),tests=dict(tests),log=sha256(log.encode()).hexdigest())


def audit(r):
    require(r['counts']=={'1_IR':2,'1_DR':8,'3_IR':2,'3_DR':8} and r['bits']==320
            and r['edges']==928 and r['total']==2946 and r['exit']==[0,0]
            and r['tests']==dict(state=20,input=20,previous=20) and min(r['seconds'])>0
            and r['probe']==sha256(Path(__file__).with_name('scan_probe.sv').read_bytes()).hexdigest()
            and all(re.fullmatch('[a-f0-9]{64}',r[k]) for k in ('request','build','log')),
            'Changed scan evidence')
    return r['counts']


if __name__=='__main__':
    print(audit(json.loads((ROOT/'scan.json').read_text())))

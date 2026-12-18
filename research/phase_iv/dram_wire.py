"""Look beyond the DFI protocol epilog at one externally driven burst pair."""
from pathlib import Path
import re
from .audio_suite import v, require
from .audio_wire import ROOT

PROBE = Path(__file__).with_name('dram_probe.sv')
MODES = ('paired','write_changed','both_changed','read_changed','masked_change')


def decode(text):
    require(text.count('SvtTestEpilog: Passed')==1 and 'FATAL ERROR' not in text and
            all(re.findall('^OVM_'+k+r'\s*:\s*(\d+)$',text,re.M)==['0']
                for k in ('WARNING','ERROR','FATAL')),'Incomplete or unclean run')
    rows = [line.split()[1:] for line in text.splitlines() if line.startswith('D ')]
    require(len(rows)==64 and re.findall(r'^DRAM_END (\d+)$',text,re.M)==['64'],'Short capture')
    for i,row in enumerate(rows):
        idx,rst,cs,op,bank,addr,we,ren,valid,wd,rd,mask = row
        require(int(idx)==i and int(rst,2)==1 and int(cs,2)==0 and
                op=={5:'100',36:'101'}.get(i,'111'),'Missing or reordered command')
        if op!='111':
            require(int(bank,16)==int(addr,16)==0,'Command address changed')
        require((int(we,16),int(ren,16),int(valid,16))==
                (15*int(9<=i<=34),15*int(48<=i<=60),15*int(57<=i<=60)),
                'Different window')
    require([i for i,row in enumerate(rows) if int(row[6],16) and 'x' not in row[9].lower()]
            ==list(range(31,35)),'Different defined write window')
    return [(int(w[9],16),int(w[11],16),int(r[10],16))
            for w,r in zip(rows[31:35],rows[57:61],strict=True)]


def compare(burst):
    """Treat masked bytes as unknown in a previously unobserved location."""
    wrong = []
    checked = 0
    require(len(burst)==4,'Expected four beats')
    for i,(write,mask,read) in enumerate(burst):
        require(0<=write<2**32 and 0<=read<2**32 and 0<=mask<=15,'Outside observed width')
        for j in range(4):
            if mask>>j&1:
                continue
            checked += 1
            if (write^read)>>(8*j)&255:
                wrong.append([i,j])
    return dict(bytes_checked=checked,mismatch=wrong)


def expected():
    return [dict(bytes_checked=n,mismatch=bad) for n,bad in
            ((16,[]),(16,[[0,0]]),(16,[]),(16,[[1,3]]),(15,[]))]


def audit(d):
    require(d['probe']==v.sha(PROBE) and 0<d['build_s']<160,'Probe drift')
    rows = d['runs']
    for name,r,z in zip(MODES,rows,expected(),strict=True):
        require(r['mode']==name and r['epilog']=='pass' and r['data']==z and
                0<r['remote_s']<150 and r['edges']==64 and
                all(re.fullmatch('[0-9a-f]{64}',r[k]) for k in ('capture','input','build')),
                'Changed evidence')
    require(len({r['build'] for r in rows})==1 and len({r['input'] for r in rows})==5
            and len({r['capture'] for r in rows})==5,'Identity drift')
    return dict(edges=320,checked=sum(r['data']['bytes_checked'] for r in rows),
                rejected=sum(bool(r['data']['mismatch']) for r in rows),
                remote_s=round(sum(r['remote_s'] for r in rows),3))


if __name__=='__main__':
    print(audit(v.read(ROOT/'dram.json')))

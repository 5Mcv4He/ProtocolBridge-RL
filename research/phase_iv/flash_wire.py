"""Activity and response checks for one asynchronous discovery sequence."""
from hashlib import sha256
from pathlib import Path
import re
import json

from research.phase_ii.audit import require
from .audio_wire import ROOT


def reverse(x,width):
    return int(f'{x:0{width}b}'[::-1],2)


def checksum(payload):
    # Reversed state and opposite shift direction to the wire probe.
    acc = reverse(0x4f4e,16)
    for value in payload:
        acc ^= reverse(value,8)
        for _ in range(8):
            acc = (acc>>1)^(0xa001 if acc&1 else 0)
    return reverse(acc,16)


def valid(page):
    return (len(page)==256 and page[:4]==b'ONFI' and
            checksum(page[:254])==int.from_bytes(page[254:],'little'))


def decode(text,mode):
    require('SvtTestEpilog:            Passed' in text and
            all(re.findall('^UVM_'+k+r' *: *(\d+)',text,re.M)==['0'] for k in ('ERROR','FATAL')),
            'Unclean or incomplete run')
    activity = re.findall(r'\| +[\w.]+\.monitor +\| +\d+ +\| +\d+ +\| +(\w+) +\|',text)
    if mode=='empty':
        require('LATCHES 0' in text and re.search(r'finish at simulation time +0\b',text)
                and not activity and 'Invalid argument to $feof' in text,'Not a vacuous pass')
        return None
    require([v for v in activity if v!='NO_OPCODE']==['RESET','READ_ID','READ_PARAMETER'],'Unexpected command sequence')
    expected = [('10',255),('10',144),('01',32),('10',236),('01',0)]
    if mode=='combined':
        lines = [l.split()[1:] for l in text.splitlines() if l.startswith('LAT ')]
        require([int(l[0]) for l in lines]==list(range(267)) and 'LATCHES 267' in text,
                'Missing transitions')
        strobes = [(l[5]+l[6],int(l[-1],16)) for l in lines[2:]]
        require([(i,z) for i,z in enumerate(strobes) if z[0]!='00']==list(zip([0,1,2,7,8],expected)),
                'Bad command positions')
        data = bytes(x for k,x in strobes if k=='00')
    else:
        require(mode=='strobed','Unknown sampler')
        events = [l for l in text.splitlines() if l.startswith(('LATCH ','OCTET '))]
        require([(i,(l.split()[1],int(l.split()[2],16))) for i,l in enumerate(events)
                 if l.startswith('LATCH ')]==list(zip([0,1,2,7,8],expected)),'Missing latch')
        samples = [l.split() for l in events if l.startswith('OCTET ')]
        require(samples[-1][2]=='1' and [int(x[1]) for x in samples]==list(range(260)) and 'OCTETS 260' in text,
                'Not a full read')
        data = bytes(int(l[-1],16) for l in samples)
        crc = checksum(data[4:-2])
        require(re.findall('^PAGE_END (.*)$',text,re.M)==[f'{crc:04x} {crc:04x} 1'],'CRC disagreement')
    require(data[:4]==b'ONFI' and valid(data[4:]),'Missing ID or invalid parameter page')
    return data


def challenges(page):
    require(valid(page),'Invalid control')
    # Exercise every position including checksum bytes. A shifted polynomial
    # in the payload is a deliberate undetected multibit error.
    seen = 0
    for i in range(2048):
        bad = bytearray(page)
        bad[i//8] ^= 1<<(i%8)
        seen += int(not valid(bad))
    alias = bytearray(page)
    for i,mask in enumerate([1,128,5]):
        alias[7+i] ^= mask
    changed = bytearray(page)
    changed[0] ^= 1
    changed[-2:] = checksum(changed[:254]).to_bytes(2,'little')
    return dict(single=seen,collision_accepted=valid(alias),wrong_identifier_rejected=not valid(changed))


def audit(rows):
    modes = ['empty','combined','strobed']
    for rec,mode in zip(rows,modes,strict=True):
        require(rec['mode']==mode and rec['exit']==[0,0] and len(rec['seconds'])==2
                and min(rec['seconds'])>0 and all(re.fullmatch('[0-9a-f]{64}',rec[k])
                    for k in ('log','build','inputs','sampler')),'Invalid execution')
        if mode=='empty':
            require(rec['bytes']==0 and rec['verdict']=='no_activity' and rec['reported_pass'],
                    'Vacuous success')
        else:
            require(rec['bytes']==260 and rec['verdict']=='valid_discovery' and rec['reported_pass']
                    and rec['challenges']==dict(single=2048,collision_accepted=True,
                                                wrong_identifier_rejected=True)
                    and re.fullmatch('[a-f0-9]{64}',rec['capture']),'Incomplete reads')
    require(rows[1]['capture']==rows[2]['capture'] and rows[1]['fixture']==rows[2]['fixture']
            and re.fullmatch('[a-f0-9]{64}',rows[1]['fixture'])
            and rows[2]['sampler']==sha256(Path(__file__).with_name('flash_probe.sv').read_bytes()).hexdigest()
            and len({r['log'] for r in rows})==3,'Different responses or replayed control')
    return dict(runs=3,active=2,build_s=round(sum(r['seconds'][0] for r in rows),3),
                simulate_s=round(sum(r['seconds'][1] for r in rows),3))


if __name__=='__main__':
    print(audit(json.loads((ROOT/'flash.json').read_text())))

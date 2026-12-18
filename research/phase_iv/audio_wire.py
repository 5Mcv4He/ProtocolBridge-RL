"""Cross-check a finite four-wire serial-audio capture against both transaction endpoints."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import re

from research.phase_ii.audit import require

ROOT = Path('experiments/phase-iv')
# Side one and side two have independent data launch offsets, despite shared WS.
FORMATS = {'shift_tx':(8,1,1), 'shift_rx':(8,1,1),
           'left':(8,0,1), 'right':(128,0,1)}


def decode(pins,width,offsets):
    require(len(pins)==3+10*width,'truncated')
    a,b,c,clk,e,f,g = [''.join(z) for z in zip(*pins,strict=True)]
    require(clk=='1'*len(pins) and a==e,'clock')
    require(a[2:]==('1'*width+'0'*width)*5+'1','boundary')
    require(b==g and c==f,'wiring')
    decoded = []
    for data,lag in zip((b,f),offsets,strict=True):
        stream = data[2+lag:2+lag+10*width]
        require(set(stream)==set('01'),'missing activity')
        seq = [int(stream[i:i+width],2) for i in range(0,len(stream),width)]
        decoded.append(list(zip(seq[::2],seq[1::2],strict=True)))
    return decoded


def reported(log,width):
    for level in ('ERROR','FATAL'):
        require(re.findall(r'^OVM_'+level+r'\s*:\s*(\d+)',log,re.M)==['0'],'methodology')
    require(log.count('SvtTestEpilog: Passed')==1 and log.count('Compare Pass')==10,
            'incomplete scoreboard')
    fields = re.compile(r"^  ((?:left|right)_channel_(?:data|length)) +integral +\d+ +'h([0-9a-fA-F]+)\s*$",re.M)
    blocks = re.split(r'\[compare_tx_env([12])_rx_env([12])\] Compare Pass\s*\n',log)
    require(len(blocks)==31,'scoreboard count')
    sides = [[],[]]
    for src,dst,text in zip(blocks[1::3],blocks[2::3],blocks[3::3],strict=True):
        require(src!=dst,'loopback')
        key = f'[compare_tx_env{src}_rx_env{dst}] '
        receive,send = key+'Receiver Transaction of env'+dst+':',key+'Transmitter Transaction of env'+src+':'
        require(text.count(receive)==text.count(send)==1 and text.index(receive)<text.index(send),'role')
        rx,tx = text.split(receive)[1].split(send)
        pair = []
        for item in (rx,tx):
            attrs = fields.findall(item)
            require(len(attrs)==4 and len(dict(attrs))==4,'fields')
            values = {k:int(x,16) for k,x in attrs}
            require(values['left_channel_length']==values['right_channel_length']==width,'slot width')
            pair.append((values['right_channel_data'],values['left_channel_data']))
        require(pair[0]==pair[1],'endpoint disagreement')
        sides[int(src)-1].append(pair[0])
    require(all(len(z)==5 and len(set(z))>1 for z in sides),'vacuous')
    return sides


def inspect(log,mode):
    width,*offsets = FORMATS[mode]
    pins = re.findall(r'^AUD (\d+) ([01zx]{7})$',log,re.M)
    require(re.findall(r'^AUDIO_CYCLES (\d+)$',log,re.M)==[str(len(pins))]
            and [int(i) for i,_ in pins]==list(range(len(pins))),'sample count')
    trace = [bits for _,bits in pins]
    ref = reported(log,width)
    def compare(rows):
        require(decode(rows,width,offsets)==ref,'payload')
    compare(trace)
    checks = Counter()
    def reject(changed,reason):
        try:
            compare(changed)
        except ValueError as error:
            require(str(error)==reason,'unrelated rejection')
            checks[reason] += 1
        else:
            raise ValueError('undetected mutation')
    for lane,(tx,rx) in enumerate(((1,6),(5,2))):
        for word in range(10):
            pos = 2+offsets[lane]+(word+1)*width-1
            for wires,reason in [([rx],'wiring'),([tx,rx],'payload')]:
                alt = trace.copy()
                bits = list(alt[pos])
                for i in wires:
                    bits[i] = str(1-int(bits[i]))
                alt[pos] = ''.join(bits)
                reject(alt,reason)
    for i in range(2,2+10*width,width):
        alt = trace.copy()
        b = list(alt[i])
        b[0] = b[4] = str(1-int(b[0]))
        alt[i] = ''.join(b)
        reject(alt,'boundary')
    reject(trace[:-1],'truncated')
    return dict(mode=mode,width=width,offsets=offsets,cycles=len(pins),frames=[len(a) for a in ref],
                rejected=dict(checks),log=sha256(log.encode()).hexdigest())


def review(rows):
    require(set(rows)==set(FORMATS),'missing configuration')
    require(len({z['log'] for z in rows.values()})==4,'duplicate record')
    for name,(width,*lags) in FORMATS.items():
        r = rows[name]
        require(r['width']==width and r['offsets']==lags and r['mode']==name
                and r['cycles']==3+10*width and r['frames']==[5,5]
                and r['rejected']==dict(wiring=20,payload=20,boundary=10,truncated=1)
                and r['simulation_s']>0 and r['build_s']>0 and r['exit']==[0,0]
                and r['probe']==sha256(Path(__file__).with_name('audio_probe.sv').read_bytes()).hexdigest(),
                'capture differs')
        require(all(re.fullmatch('[a-f0-9]{64}',r[k]) for k in ('build','log','request')),'digest')
    builds = {(r['build'],r['build_s']) for r in rows.values()}
    require(len(builds)==2,'unexpected builds')
    return dict(frames=sum(sum(z['frames']) for z in rows.values()),
                mutations=sum(sum(z['rejected'].values()) for z in rows.values()),
                compile_seconds=round(sum(s for _,s in builds),3),
                simulation_seconds=round(sum(r['simulation_s'] for r in rows.values()),3))


if __name__=='__main__':
    print(review(json.loads((ROOT/'audio.json').read_text())))

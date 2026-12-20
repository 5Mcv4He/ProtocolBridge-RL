"""Independent schedules and event-level oracles. The candidate only sees its own input ports."""
from collections import deque
from fractions import Fraction
from itertools import product
from pathlib import Path
from random import Random

from research.phase_ii.audit import require


def power(rng,n):
    # Exercise every reachable state with all next input triples, including cancellation.
    reach = [(),(1,),(1,1),(1,1,1),(1,1,1,5),(1,1,1,5,7),(1,1,1,5,7,7)]
    state = 'off'
    def step(code):
        nonlocal state
        sleep,idle,good = [bool(code&mask) for mask in (4,2,1)]
        if code<0:
            state = 'off'
        elif state=='off':
            if not sleep:
                state = 'ramp'
        elif state=='isolated':
            state = 'off'
        elif not good:
            state = 'ramp'
        elif state in ('ramp','restore','save'):
            state = {'ramp':'restore','restore':'run','save':'isolated'}[state]
        elif not sleep:
            state = 'run'
        elif state=='drain' and idle:
            state = 'save'
        else:
            state = 'drain'
        return (code+8, (state!='off')*8+(state not in ('run','drain'))*4+
                (state=='save')*2+(state=='restore'))
    for path,code in product(reach,range(8)):
        for x in (-1,*path,code):
            yield step(x)
    for _ in range(n):
        yield step(rng.randrange(-8,8) if rng.randrange(10)==0 else rng.randrange(8))


def timestamp(rng,n):
    last = 0
    missed = False
    slot = None
    start = 0
    # Absolute event index, not a second wrapping counter.
    for i in range(4200+n):
        code = (0,12,15,12,14,10,9)[i] if i<7 else rng.randrange(8,16)
        if i in (4096,4097,4098):
            code = 12
        if i>=4200 and rng.randrange(30)==0:
            code &= 7
        if not code&8:
            start,last,missed,slot = i+1,0,False,None
        else:
            if code&1:
                missed = False
            if code&2:
                slot = None
            if code&4:
                missed |= slot is not None
                last = slot = (i-start)%4096
        yield code, ((slot is not None)<<13)+(last<<1)+missed


def dma(rng,n):
    pending = deque()
    def step(rst,start,cancel,ready,base,pitch,rows,size):
        done = 0
        if not rst or cancel:
            pending.clear()
        elif pending:
            if ready:
                pending.popleft()
                done = int(not pending)
        elif start:
            for row in range(rows+1):
                for offset in range(0,size+1,4):
                    addr = (base+row*pitch+offset)%4096
                    mask = (1<<min(4,size+1-offset))-1
                    pending.append((addr,mask))
        a,m = pending[0] if pending else (0,0)
        inputs = (rst<<29)|(start<<28)|(cancel<<27)|(ready<<26)|(base<<14)|(pitch<<6)|(rows<<4)|size
        return inputs, (bool(pending)<<17)|(a<<5)|(m<<1)|done
    yield step(0,1,0,1,0,0,0,0)
    for width in range(16):
        yield step(1,1,0,1,4093,21,3,width)
        while pending:
            yield step(1,1,0,0,17,8,1,2)
            yield step(1,0,0,1,0,0,0,0)
        yield step(1,1,0,0,3,0,2,width)
        yield step(1,0,1,0,3,0,2,width)
    for _ in range(n):
        yield step(int(rng.randrange(37)!=0),rng.randrange(2),int(not rng.randrange(19)),rng.randrange(2),
                   rng.randrange(4096),rng.randrange(256),rng.randrange(4),rng.randrange(16))


def fir(rng,n):
    history = [0,0]
    held = 0
    for i in range(1024+n):
        if i<1024:
            rst,valid,sample = int(i%4!=0),int(i%4!=2),i//4 if i%4==1 else 0
        else:
            rst,valid,sample = int(bool(rng.randrange(23))),rng.randrange(2),rng.randrange(256)
        clipped = False
        if not rst:
            history,held = [0,0],0
        elif valid:
            x = int.from_bytes(bytes([sample]),'big',signed=True)
            taps = [x,*history]
            result = round(Fraction(sum(a*b for a,b in zip(taps,(5,-3,2))),4))
            held = min(127,max(-128,result))
            clipped = result!=held
            history = taps[:2]
        yield (rst<<9)|(valid<<8)|sample, ((rst and valid)<<9)|((held%256)<<1)|clipped


FUNCTIONS = dict(isolated_power_domain=(4,power),timestamp_capture=(4,timestamp),
                 stride_dma=(30,dma),saturating_fir=(10,fir))


def wires(signal,widths):
    pos = sum(widths)
    result = []
    for width in widths:
        result.append(f'{signal}[{pos-1}:{pos-width}]')
        pos -= width
    return ','.join(result)


def material(contract,role):
    seed,n = {'public':(241,128),'terminal':(671,2048),'heldout':(937,1500)}[role]
    iw,steps = FUNCTIONS[contract.family]
    widths = [w for w,k in contract.outputs]
    ow = sum(widths)
    rows = []
    # Replay exactly the same drive sequence clean and with independent observation faults.
    # Neither drive history nor position modulo a short period predicts the alarm.
    trajectory = list(steps(Random(seed),n))
    rng = Random(3001*seed)
    masks = [1<<i for i in range(ow)]
    masks += [0 if not rng.randrange(2) else rng.randrange(1,2**ow)
              for _ in range(len(trajectory)-ow)]
    rng.shuffle(masks)
    if contract.observer:
        masks[0] = rng.randrange(1,2**ow)
    clean = [0]*len(trajectory)
    for changes in ([clean,masks] if contract.observer else [clean]):
        for (inputs,out),mask in zip(trajectory,changes,strict=True):
            require(0<=inputs<2**iw and 0<=out<2**ow,'Packing overflow')
            rows.append(f'{inputs:0{iw}b}{out:0{ow}b}{out^mask:0{ow}b}{int(bool(mask))}')
    tb = Path(__file__).with_name('monitor.sv').read_text()
    inp = [1,1,1,1,12,8,2,4] if steps is dma else [1,1,8] if steps is fir else [1]*iw
    ports = wires('driven',inp)
    if contract.observer:
        device = f"checker_dut dut(clk,{ports},{wires('observed',widths)},bad);"
        before = ''
        after = """if(bad!==alarm) begin
        $display("DIFF %0d alarm %b %b",i,alarm,bad); $finish; end"""
    else:
        device = f"target dut(clk,{ports},{wires('produced',widths)});"
        before = """if(i>0 && produced!==previous) begin
        $display("DIFF %0d stable %b %b",i,previous,produced); $finish; end"""
        after = """if(produced!==expected) begin
        $display("DIFF %0d edge %b %b",i,expected,produced); $finish; end"""
    for key,value in dict(ROW_BITS=iw+2*ow+1,INPUT_BITS=iw,OUTPUT_BITS=ow,COUNT=len(rows),
                          DEVICE=device,BEFORE=before,AFTER=after).items():
        tb = tb.replace(key,str(value))
    return tb,'\n'.join(rows)+'\n',len(rows)

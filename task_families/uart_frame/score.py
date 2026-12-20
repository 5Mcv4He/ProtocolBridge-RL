"""Expand accepted frames offline, cross-check against absolute deadlines, then sample HDL."""
from pathlib import Path
from random import Random

from research.phase_ii.audit import require


def schedule(p,role):
    rng = Random({'public':2257,'terminal':7919,'heldout':39041}[role])
    values = [0,255,1,128,85,170,103] if role=='public' else list(range(256))
    rng.shuffle(values)
    yield 0,1,0,3
    for i,b in enumerate(values):
        if i%11==3:
            yield 0,1,rng.randrange(256),3
        for _ in range(i%3):
            yield 1,0,rng.randrange(256),3
        # Bit times are expanded as a waveform, without simulating an HDL counter.
        body = [(b>>offset)&1 for offset in range(8)]
        if p.parity:
            body.append(sum(body)%2)
        for pos,bit in enumerate([0]+body+[1]):
            for t in range(16):
                if not pos and not t:
                    yield 1,1,b,bit
                else:
                    yield 1,(1 if i%3==0 else rng.randrange(2)),rng.randrange(256),bit
        # A high valid on the retirement edge must not start a new frame.
        yield 1,int(i%2==0),b^255,3
    for _ in range(3):
        yield 1,0,0,3


def vectors(p,role):
    start = byte = None
    series = list(schedule(p,role))
    for i,(active,valid,data,pins) in enumerate(series):
        if not active:
            require(start is None,'Busy reset outside historical contract')
        elif start is None and valid:
            start,byte = i,data
        if start is not None and i-start==p.length*16:
            start = None
        if start is None:
            value = 3
        else:
            symbol = (i-start)//16
            value = (0 if not symbol else (byte>>(symbol-1))&1 if symbol<=8 else
                     byte.bit_count()&1 if p.parity and symbol==9 else 1)
        require(value==pins,'Schedule and sampled oracle disagree')
        yield active,valid,data,pins


def material(p,role):
    tb = Path(__file__).with_name('monitor.sv').read_text()
    lines = []
    tx = p.role=='tx'
    # Each phase covers both clean and faulty observations, including simultaneous faults.
    flips = (0,) if tx else (0,1,2,3,4)
    for mask in flips:
        for i,(active,valid,data,pins) in enumerate(vectors(p,role)):
            change = mask if mask<4 else i%4
            lines.append(f'{active}{valid}{data:08b}{pins:02b}{pins^change:02b}{int(bool(change))}')
    if tx:
        device = 'uart_tx dut(clk,rst_n,valid,data,produced[1],produced[0]);'
        before = """if (i>0 && produced!==rows[i-1][4:3]) begin
          $display("DIFF %0d stable %b %b",i,rows[i-1][4:3],produced); $finish;
        end"""
        after = """if (produced!==pins) begin
          $display("DIFF %0d pins %b %b",i,pins,produced); $finish;
        end"""
    else:
        device = 'uart_check dut(clk,rst_n,valid,data,observed[1],observed[0],alarm);'
        before = ''
        after = """if (alarm!==bad) begin
          $display("DIFF %0d alarm %b %b",i,bad,alarm); $finish;
        end"""
    tb = tb.replace('N_ROWS',str(len(lines))).replace('DEVICE',device)
    return tb.replace('BEFORE',before).replace('AFTER',after),'\n'.join(lines)+'\n',len(lines)

"""Qualify clean 8E1 traffic by independent wire reconstruction and pulse timing."""
from pathlib import Path
import re

from task_families.repair_conditions_v2 import require
from verification_resources.uart_active_v1.bank import DIR, ROOT, parse


def render():
    text = (ROOT/DIR/'tb.sv').read_text()
    # Preserve the original 8N1 installation and change only the sampling schedule.
    for old, new in [('8N1', '8E1'), ('age==152', 'age==168'), ('age>=24 &&', 'age>=24 && age<152 &&'),
                     ('i<10;', 'i<11;'), ('if(i<9)', 'if(i<10)'), ('::NO_PARITY', '::EVEN_PARITY')]:
        require(text.count(old) == 1, 'Changed 8N1 harness')
        text = text.replace(old, new)
    return text.encode()


def audit(raw, gap, log):
    data = parse(raw)
    for severity in ('ERROR', 'FATAL'):
        require(re.findall(r'^UVM_'+severity+r'.*$', log, re.M) == ['UVM_'+severity+' :    0'],
                'Incomplete simulation')
    require(not re.search(r'^(Fatal|Error-|Error:|PB_ERROR)', log, re.M), 'Simulator error')
    lines = [s for s in log.splitlines() if s.startswith('PB_')]
    require(len(lines) == 15*len(data)+1 and lines[-1] == f'PB_DONE {len(data)} {gap}', 'Missing frame')
    frames = []
    for i, byte in enumerate(data):
        group = lines[15*i:15*i+15]
        start = int(group[0].split()[1])
        bits = format(byte, '08b')[::-1]
        parity = bits.count('1') % 2
        for j, bit in enumerate('0'+bits+str(parity)+'1'):
            require(group[j] == f'PB_BIT {start+16*j} {j} {bit}', 'Unexpected 8E1 sample')
        tick = start+161
        require(group[11].split()[:4] == ['PB_RX', str(tick), f'{byte:02x}', f'{byte:02x}'],
                'Wrong receiver data or valid cycle')
        require(group[12:] == [f'PB_WIDE {tick}', f'PB_WIDE {tick+1}', f'PB_STRETCH {tick+2}'],
                'Missing pulse control')
        frames.append((start, byte, parity))
    periods = [b[0]-a[0] for a, b in zip(frames, frames[1:])]
    require(periods and all(p >= max(176, 161+gap) for p in periods), 'Insufficient separation')
    require({x[2] for x in frames} == {0, 1} and any(a[1] == b[1] for a, b in zip(frames, frames[1:])),
            'Both parity values and a repeated frame required')
    return frames

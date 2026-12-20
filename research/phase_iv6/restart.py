"""Five-edge write restart probe. No random vectors or scorer transition logic."""
from pathlib import Path

from research.phase_ii.challenge import simulate
from task_families.burst_audit import design
from verification_components.rtl_interface_v1.ports import strip_comments

SUBMISSION = '539ef928214907d47972e29b3917cfea5d014f323aeb8b59b7348501b7574987'


def probe(prefix, src, restart):
    # Commit one word, then snapshot with or without a concurrent command.
    # Both snapshots must see the committed word. Only the low byte differs.
    inputs = [
        (1,0,0,0,0,0,0,0,0,0,0,0),
        (0,0,0,1,0,0,0,0,0,0,0,0),
        (0,0,0,0,0,1,0x12345678,0,0,0,0,0),
        (0,0,0,int(restart),0,0,0,0,1,0,0,0),
        (0,0,0,0,0,0,0,0,0,0,1,0x12345679),
    ]
    widths = (1,1,1,1,1,1,32,4,1,1,1,32)
    expected = ['00000000000','10000000000','10000000000','11000000000','11111100011']
    lines = [''.join(f'{i:0{n}b}' for i,n in zip(row,widths,strict=True))+out
             for row,out in zip(inputs,expected,strict=True)]
    tb = Path(design.__file__).with_name('monitor.sv').read_text().replace('N_ROWS','5')
    return simulate(prefix, (tb,'\n'.join(lines)+'\n',5),strip_comments(src))


def controls(prefix, src):
    p = design.Profile(True, False, False)
    candidates = {k:p.program(k) for k in design.LEGAL}
    candidates['submitted'] = src
    candidates['local_edit'] = src.replace('wire wc_here = wc || put;', 'wire wc_here = put;')
    return {k:[probe(prefix,s,b) for b in (False,True)] for k,s in candidates.items()}

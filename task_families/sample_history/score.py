"""Exercise every reachable reference transition and independent contiguous traces."""
from functools import lru_cache
from itertools import product
from pathlib import Path
from random import Random

from task_families.transaction_paths import score as pins
from .design import require

STAGES = ('public','terminal','heldout')


def alphabet(d):
    return product(*(range(1<<w) for w,_ in d.INPUTS))


@lru_cache(maxsize=32)
def paths(d, mode):
    # Breadth-first prefixes, including a reset that the candidate must obey.
    route = {None:(d.RESET,)}
    todo = [None]
    for current in todo:
        for row in alphabet(d):
            state, _ = d.step(mode, current, row)
            if state not in route:
                route[state] = route[current]+(row,)
                todo.append(state)
    return tuple(route.items())


def drivers(d, mode, stage):
    require(stage in STAGES, 'Unknown stage')
    yield d.RESET
    if stage!='heldout':
        yield from d.PROBES
    if stage=='terminal':
        for _, path in paths(d, mode):
            for row in alphabet(d):
                yield from path
                yield row
                yield d.PROBES[0]
        return
    rng = Random(5291 if stage=='public' else 5813)
    for _ in range(64 if stage=='public' else 2048):
        yield (int(not rng.randrange(89)), *(rng.getrandbits(w) for w,_ in d.INPUTS[1:]))


def packets(c, stage):
    state = None
    for row in drivers(c.device, c.mode, stage):
        state, out = c.device.step(c.mode, state, row)
        yield pins.bits(c.inputs,row), pins.bits(c.outputs,out)


@lru_cache(maxsize=48)
def material(c,stage):
    traces = list(packets(c, stage))
    drive, answer = list(c.inputs), list(c.outputs)
    if c.observer:
        drive += c.outputs
        answer = [(1,'bad')]
        # Every clean edge is a false-alarm control. Repeat from reset with errors.
        rows = [x+y+'0' for x,y in traces]
        if stage=='terminal':
            # Compare the same observed outputs against both legal rules.
            for mode in c.device.RULES:
                state = None
                for row, (x,y) in zip((c.device.RESET, *c.device.PROBES), traces):
                    state, output = c.device.step(mode, state, row)
                    got = pins.bits(c.outputs,output)
                    rows.append(x+got+str(int(got!=y)))
        rng = Random(153+STAGES.index(stage))
        for i,(x,y) in enumerate(traces):
            mask = 1<<((i-i//3)%len(y)) if stage=='terminal' else rng.getrandbits(len(y))
            if i%3==2:
                mask = 0
            rows.append(x+format(int(y,2)^mask, f'0{len(y)}b')+str(int(bool(mask))))
    else:
        rows = [x+y for x,y in traces]
    wires = [*pins.slices('stimulus',drive), *pins.slices('actual',answer)]
    tb = Path(pins.__file__).with_name('monitor.sv').read_text()
    tb = tb.replace('reg clk;', 'reg clk = 0;').replace('  clk=0;', '')
    tb = tb.replace('    {stimulus,answer}', '    #1 {stimulus,answer}').replace('#4;', '#3;')
    for key,value in dict(ROW_WIDTH=len(rows[0]),DRIVE_WIDTH=sum(w for w,_ in drive),
                          ANSWER_WIDTH=sum(w for w,_ in answer),TOTAL=len(rows),
                          CONNECT=', '.join(wires)).items():
        tb = tb.replace(key,str(value))
    return tb,'\n'.join(rows)+'\n',len(rows)

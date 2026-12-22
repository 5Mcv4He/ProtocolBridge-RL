"""Enumerate transitions of the specification, not the unknown implementation."""
from functools import lru_cache
from itertools import product
from random import Random

from pathlib import Path
from task_families.transaction_paths import score as pins
from task_families.transaction_paths.score import bits,slices
from .design import FORK, RULES, Stream

STAGES = ('public','terminal','heldout')


def reset():
    return (1,0,0,0,0)


def step(c,state,row):
    if row[0]:
        return None,(0,0,0)
    if c.family == FORK:
        _,put,dest,code,ready = row
        # Represent the obligations as individual copies for each sink.
        copies = dict(state or ())
        recipients = [i for i in copies if ready >> i & 1]
        if c.mode == 'atomic' and len(recipients) < len(copies):
            recipients = []
        value = 0
        for i in recipients:
            value = copies.pop(i)
        accept = put and dest and not copies and (not state or c.mode != 'fenced')
        if accept:
            copies = {i:code for i in range(2) if dest >> i & 1}
        return tuple(copies.items()) or None,(int(bool(accept)),sum(1<<i for i in recipients),value)

    _,valid,last,value,allow = row
    # Unlocked state is either None (initial preference) or 'other'.
    if state in (0,1):
        order = [state]
    else:
        order = [1,0] if c.mode == 'second' or state == 'other' else [0,1]
    for i in order:
        if allow and valid >> i & 1:
            tail = last >> i & 1
            idle = 'other' if c.mode == 'rotate' and i == 0 else None
            return idle if tail else i,(1<<i,value >> i & 1,tail)
    return state,(0,0,0)


def predict(c,seq):
    state = None
    for row in seq:
        state,out = step(c,state,row)
        yield out


def alphabet(c):
    return product(*(range(1<<w) for w,_ in c.inputs))


@lru_cache(maxsize=24)
def representatives(c):
    paths = {None:(reset(),)}
    pending = [None]
    for state in pending:
        for row in alphabet(c):
            next_state,_ = step(c,state,row)
            if next_state not in paths:
                paths[next_state] = paths[state]+(row,)
                pending.append(next_state)
    return tuple(paths.values())


def drivers(c,role):
    if role == 'terminal':
        # Reset before each witness. Append a probe to observe next-state errors.
        probe = (0,1,3,2,3) if c.family == FORK else (0,3,3,1,1)
        for path in representatives(c):
            for row in alphabet(c):
                yield from path
                yield row
                yield probe
        return
    seed,n = {'public':(239,130),'heldout':(4969,1831)}[role]
    rng = Random(seed)
    yield reset()
    if c.family == FORK:
        yield from [(0,1,3,2,0),(0,1,1,3,1),(0,1,3,0,2),(0,1,2,1,3),(0,0,0,0,3)]
    else:
        yield from [(0,3,3,2,1),(0,3,0,2,1),(0,2,3,1,1),(0,1,3,2,1),(0,3,3,3,1),
                    reset(),(0,2,0,1,1),(0,1,3,2,1)]
    for _ in range(n):
        yield (int(not rng.randrange(43)),*(rng.getrandbits(w) for w,_ in c.inputs[1:]))


@lru_cache(maxsize=36)
def material(c,role):
    seq = tuple(drivers(c,role))
    rows = list(common_rows(c)) if role == 'terminal' else []
    drive = list(c.inputs)
    answer = c.outputs
    packets = [(bits(c.inputs,x),bits(c.outputs,y))
               for x,y in zip(seq,predict(c,seq),strict=True)]
    if c.observer:
        drive += c.outputs
        answer = [(1,'bad')]
        width = len(packets[0][1])
        rows.extend(x+y+'0' for x,y in packets)
        rng = Random(731+STAGES.index(role))
        for i,(x,y) in enumerate(packets):
            if role == 'terminal':
                mask = 0 if i%2 else 1<<((i//2)%width)
            else:
                mask = rng.getrandbits(width) if rng.randrange(3) else 0
            rows.append(x+format(int(y,2)^mask,f'0{width}b')+str(int(bool(mask))))
    else:
        rows.extend(x+y for x,y in packets)
    wires = [*slices('stimulus',drive),*slices('actual',answer)]
    tb = Path(pins.__file__).with_name('monitor.sv').read_text()
    tb = tb.replace('reg clk;', 'reg clk = 0;').replace('  clk=0;', '')
    tb = tb.replace('    {stimulus,answer}', '    #1 {stimulus,answer}').replace('#4;', '#3;')
    for key,value in dict(ROW_WIDTH=len(rows[0]),DRIVE_WIDTH=sum(w for w,_ in drive),
                          ANSWER_WIDTH=sum(w for w,_ in answer),TOTAL=len(rows),
                          CONNECT=', '.join(wires)).items():
        tb = tb.replace(key,str(value))
    return tb,'\n'.join(rows)+'\n',len(rows)


def common_rows(c):
    """Every rule faces identical timed inputs including all observed pins."""
    seq = tuple(drivers(c,'public'))[:6 if c.family == FORK else 9]
    gold = list(predict(c,seq))
    for rule in RULES[c.family]:
        other = Stream(c.family,rule,c.observer)
        for row,out,got in zip(seq,gold,predict(other,seq),strict=True):
            answer = bits(c.outputs,out)
            if c.observer:
                answer = bits(c.outputs,got)+str(int(got!=out))
            yield bits(c.inputs,row)+answer
        if not c.observer:
            break

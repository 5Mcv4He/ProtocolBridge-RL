"""Compare every specified output on every admissible isolated valuation.

Use one bit per input row per output. Row zero is the least significant bit
of each plane. This is a requirement comparison, not a simulated execution.
"""
from functools import lru_cache
from hashlib import sha256
from .audio_suite import check, c, require


@lru_cache(maxsize=1)
def inputs():
    p = next(c.ports())
    _,rows = check.table(p,'public')
    def pack(bits):
        return int(''.join(map(str,bits))[::-1],2)
    return {pin:pack(b[i] for b,_,_,_ in rows) for i,pin in enumerate(c.INPUTS)}


SIZE = 6144
ONES = (1<<SIZE)-1


def signature(value):
    return sha256(value.to_bytes(3*SIZE//8,'little')).hexdigest()


def join(planes):
    return sum(x<<(i*SIZE) for i,x in enumerate(planes))


@lru_cache(maxsize=12)
def goal(p):
    _,rows = check.table(p,'public')
    return join(int(''.join(str(t[i]) for _,_,t,_ in rows)[::-1],2) for i in range(3))


@lru_cache(maxsize=4096)
def behavior(text):
    def visit(t):
        if isinstance(t,str):
            if t in inputs():
                return inputs()[t]
            require(t in ("1'b1","1'b0"),'Unknown term')
            return int(t[-1])*ONES
        a = visit(t[1])
        if t[0]=='~':
            return a^ONES
        b = visit(t[2])
        return {'&':a&b,'^':a^b,'|':a|b}[t[0]]
    try:
        trees = check.parse(text.encode())
    except check.logic.Invalid:
        return None
    return join(visit(t) for t in trees)


def delta(p,before,after):
    a,b = behavior(before),behavior(after)
    if a is None or b is None:
        return dict(valid_before=a is not None,valid_after=b is not None)
    start,end = a^goal(p),b^goal(p)
    return dict(before=start.bit_count(),after=end.bit_count(),corrected=(start&~end).bit_count(),
                broken=(end&~start).bit_count(),retained=SIZE*3-(start|end).bit_count(),
                changed=[key for i,key in enumerate(c.OUTPUTS) if ((a^b)>>(i*SIZE))&ONES])


def collisions():
    out = []
    for p in c.ports():
        bad = {k:behavior(c.program(p,k))^goal(p) for k in c.FAULTS}
        require(len(set(bad.values()))==len(c.FAULTS) and all(bad.values()),'Indistinct defect')
        single = bad['boundary']|bad['retention']
        both = bad['combined']
        out.append(dict(port=p.name,language=signature(goal(p)),
                        single_only=(single&~both).bit_count(),combined_only=(both&~single).bit_count()))
    require(len({r['language'] for r in out})==len(out),'Same accepted behavior')
    return out


if __name__=='__main__':
    print(collisions())

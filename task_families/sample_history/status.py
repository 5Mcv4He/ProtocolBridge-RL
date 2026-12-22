"""Keep a discontinuity visible without revealing the timestamp recovery rule."""
from functools import lru_cache
from pathlib import Path
import sys
from research.phase_iv6.coverage import digest, require
from . import common, timebase


@lru_cache(maxsize=4)
def public(c):
    require(c.device==timebase, 'Status probe requires a timestamp interface')
    tb, vectors, n = common.public(c)
    lines = vectors.splitlines()
    # Replace the tail with a reset and seven samples. Before the final
    # reading the extended time is 23, then the observed low bits jump by 6.
    state = None
    words = [timebase.RESET,*timebase.PROBES[:7]]
    trace = []
    for row in words:
        state, y = timebase.step('discard', state, row)
        got = common.score.pins.bits(c.outputs,y)
        trace.append(common.score.pins.bits(c.inputs,row)+got+('0' if c.observer else ''))
    require(state==23 and y==(0,1,23), 'Changed history')
    if c.observer:
        # Both variants must reject a discontinuity reported as an accepted event.
        trace[-1] = trace[-1][:6] + '10' + format(29,'06b') + '1'
    else:
        # On just this edge check event_ok and missed. The actual stamp and
        # all other cycles still have to meet the complete terminal contract.
        trace[-1] = trace[-1][:-6]+'000000'
        marker = 'if(answer!==actual)'
        require(tb.count(marker)==1,'Unknown harness')
        tb = tb.replace(marker,f'if(i=={n-1} ? (answer[7:6]!==actual[7:6]) : (answer!==actual))')
    lines[-len(trace):] = trace
    return tb,'\n'.join(lines)+'\n',n


def material(c, role):
    return public(c) if role=='public' else common.score.material(c,role)


class Grade(common.Grade):
    method = 'sample-status-public-1'
    steps = sys.modules[__name__]

    @classmethod
    def identity(cls):
        files = super().identity()
        p = Path(common.__file__)
        files[str(p.relative_to(Path(__file__).parents[2]))] = digest(p)
        return files

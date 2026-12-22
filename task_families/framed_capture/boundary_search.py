"""Make two distinct channel capture bugs distinguishable at external pins."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json

WIDTHS = (1,6,7,8,9,14,15,16)
PATTERN = '0001101011110010'
FAULTS = ('owner','count')
STARTS = {'blank':'[]\n','debug':'[0,8,8]\n'}


def programs():
    for size in (2,3):
        for first in (0,1):
            for runs in product(WIDTHS,repeat=size):
                if sum(runs)<=24:
                    yield (first,*runs)


def stream(word):
    ws = [word[0]^(j%2) for j,n in enumerate(word[1:]) for _ in range(n)]
    return [(1,0,0,0,0,0)]+[(0,1,w,int(PATTERN[i%16]),0,0) for i,w in enumerate(ws)]+[(0,0,0,0,0,0)]


def events(word,bug):
    # Dates of byte completion are independent of the bit values.
    end = 0
    for j,width in enumerate(word[1:]):
        side = word[0]^(j%2)
        if j and bug=='owner' and word[j]%8==7:
            yield end+1,side
        step = 7 if bug=='count' else 8
        for pos in range(8,width+1,step):
            yield end+pos,side
        end += width


def pins(word,bug=None):
    done = dict(events(word,bug))
    left = pair = None
    lost = 0
    for i in range(sum(word[1:])+2):
        side = done.get(i)
        accept = side==1 and left is not None
        yield int(pair is not None),lost,pair or 0,int(accept and pair is None)
        if side is not None:
            byte = int((PATTERN*2)[i-8:i],2)
            if side==0:
                left = byte
            elif accept:
                if pair is None:
                    pair = (left<<8)|byte
                else:
                    lost = 1
                left = None


@lru_cache(maxsize=512)
def hits(word):
    gold = list(pins(word))
    return tuple(f for f in FAULTS if list(pins(word,f))!=gold)


@dataclass(frozen=True)
class Goal:
    faults: tuple

    family = "stereo_fault_search"

    def source(self,kind):
        return STARTS[kind]

    @property
    def name(self):
        return 'boundary_search_'+'_'.join(self.faults)

    def spec(self):
        return f"""Submit stimulus.json, a JSON array [first,n,m] or [first,n,m,k]. first is
the first channel (0 left, 1 right). Alternate channels over two or three runs.
Each run length must be in {list(WIDTHS)}. Use at most 24 data clocks.
Start from reset. At each clock send one bit from repeating {PATTERN},
starting at the first bit and never restarting at run changes. Append one idle clock.
Each run groups its own bits into disjoint bytes, MSB first. Discard a partial tail.
A complete left byte replaces the saved left. A complete right byte with a saved
left consumes that left and publishes the pair (left high) if the mailbox is empty.
If already full, discard the new pair and set sticky loss. No reads or clears.
Observe publish on the completing clock and full, loss and stored pair before
every edge, including idle. Two separate faulty receivers follow these rules except
owner also completes a byte on the first bit after switching away from a seven-bit
tail, using that tail plus this bit and assigning it to the NEW side. This bit
still starts the new run. count reuses each completed byte's last bit to start the
next byte in that run. Detect a fault iff any observed pin differs from the
correct receiver. Detect exactly {', '.join(self.faults)}. Minimize total data clocks.
"""

    def solutions(self):
        feasible = [w for w in programs() if hits(w)==self.faults]
        cost = min(sum(w[1:]) for w in feasible)
        return tuple(w for w in feasible if sum(w[1:])==cost)


def objects():
    return (Goal(FAULTS[:1]),Goal(FAULTS[1:]),Goal(FAULTS))


def evaluate(job,text):
    try:
        w = json.loads(text)
    except (ValueError,RecursionError):
        w = None
    if (not isinstance(w,list) or len(w) not in (3,4) or not all(type(i) is int for i in w)
            or tuple(w) not in programs()):
        return None,'invalid'
    if hits(tuple(w))!=job.faults:
        return 0,'wrong_fault_set'
    if tuple(w) not in job.solutions():
        return 0,'nonminimal'
    return 1,'optimal'

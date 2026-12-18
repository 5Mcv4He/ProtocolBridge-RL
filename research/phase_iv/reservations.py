"""Reserve request, token and estimated cost headroom including in-flight calls.

One controller must hold the output directory lock for its lifetime. On
restart reconcile all issued requests against their durable receipts first.
Uncertain outcomes keep the campaign closed. No implicit network retries.
"""
from dataclasses import dataclass
from threading import RLock

from research.phase_ii.audit import require


@dataclass(frozen=True)
class Charge:
    prompt: int
    output: int
    hit: int = 0

    def __post_init__(self):
        require(all(type(x) is int for x in (self.prompt,self.output,self.hit)) and
                0<=self.hit<=self.prompt and self.output>=0, 'Bad token accounting')

    @property
    def tokens(self):
        return self.prompt+self.output

    @property
    def full(self):
        return 2*self.prompt+8*self.output


class Reservations:
    def __init__(self,requests,tokens,micro_cny):
        self.limits = requests,tokens,micro_cny
        self.lock = RLock()
        self.pending = {}
        self.received = {}
        self.counts = Charge(0,0)

    def book(self,key,upper):
        with self.lock:
            require(key not in self.received and key not in self.pending,'Duplicate request')
            n,t,c = self.limits
            items = [self.counts,upper,*self.pending.values()]
            require(len(self.received)+len(self.pending)<n and
                    sum(i.tokens for i in items)<=t and sum(i.full for i in items)<=c,
                    'Out of budget including reservations')
            self.pending[key] = upper

    def settle(self,key,actual):
        with self.lock:
            upper = self.pending[key]
            require(actual.prompt<=upper.prompt and actual.output<=upper.output,'Exceeded estimate')
            self.received[key] = self.pending.pop(key)
            z = self.counts
            self.counts = Charge(z.prompt+actual.prompt,z.output+actual.output,z.hit+actual.hit)

    def snapshot(self):
        with self.lock:
            z = self.counts
            return dict(tokens=z.tokens,undiscounted_micro_cny=z.full,
                        peak_estimate_micro_cny=round((25*z.full-49*z.hit)/25))

"""Identify a fault behavior, not just an observed departure from the good response."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations,product
import json
from research.phase_ii.audit import require
from task_families.pin_atpg import design as pin

GATES = 'pin_atpg'
MAP = 'structured-stimulus-task-v1'
STARTS = ('generate','extend')
FAULTS = ('alias','wrong_bank','reverse','lost_high','drop','cross','stale','full')


@dataclass(frozen=True)
class Adapter:
    name: str
    pins = ('a2','a1','a0','s1','s0','d1','d0')
    outputs = ('valid','bank','p1','p0','we1','we0','v1','v0')
    sites = FAULTS

    def read(self,pattern,fault=None):
        address,enable,data = int(pattern[:3],2),int(pattern[3:5],2),int(pattern[5:],2)
        if address>=6 and fault!='full':
            return '0'*8
        bank,local = divmod(address,3)
        bank = min(bank,1)
        if self.name=='stripe':
            local,bank = divmod(address,2)
        if fault=='alias':
            local &= 1
        if fault=='wrong_bank':
            bank = 1-bank
        if fault=='reverse':
            data = (data%2)*2+data//2
        if fault=='lost_high':
            enable &= 1
        if fault=='drop' and enable==3:
            enable = 0
        if fault=='cross':
            enable = (enable%2)*2+enable//2
        return f'{1}{bank}{local:02b}{enable:02b}{data if fault=="stale" else enable&data:02b}'

    def spec(self):
        rule = ('bank=a%2, p=a//2' if self.name=='stripe' else
                'bank=min(1,a//3), p=a%3')
        return f"""A local two-target write adapter accepts a three-bit word index a,
two byte enables s, and two representative lane data bits d. For addresses
0..5 output valid=1, {rule}, we=s and v=d AND we.
Invalid addresses 6,7 give zero on ALL outputs. No state. The alternative
single faults (applied separately, on valid inputs unless noted):
alias forces p1 low. wrong_bank inverts bank. reverse exchanges d1,d0 before
masking. lost_high clears we1. drop clears we for s=3. cross exchanges
we1,we0. stale reports v=d without masking. full treats 6 and 7 as valid,
using the stated formulas too. Changes to we also affect v."""


def devices():
    yield from pin.targets()
    yield Adapter('banks')
    yield Adapter('stripe')


def label(f):
    return 'healthy' if f is None else f if isinstance(f,str) else f[0]+' stuck at '+f[1]


@lru_cache(None)
def dictionary(c):
    pats = tuple(map(''.join,product('01',repeat=len(c.pins))))
    return {f:tuple(c.read(x,f) for x in pats) for f in (None,*c.sites)}


@lru_cache(None)
def witnesses(c,f):
    table = dictionary(c)
    vectors = sorted(set(table.values()))
    pairs = (list(combinations(vectors,2)) if f=='all' else
             [(table[f],r) for r in vectors if r!=table[f]])
    full = (1<<len(pairs))-1
    masks = [sum(1<<j for j,(a,b) in enumerate(pairs) if a[i]!=b[i]) for i in range(len(vectors[0]))]
    # Unit-cost set cover over rival signatures. Each layer adds one distinct pattern.
    states = {0:()}
    for _ in range(len(pairs)):
        for covered,seq in list(states.items()):
            for i,mask in enumerate(masks):
                key = covered|mask
                if key not in states:
                    states[key] = seq+(i,)
                    if key==full:
                        return states[key]
    raise ValueError('No separating sequence')


@dataclass(frozen=True)
class Case:
    c: object
    fault: object

    @property
    def name(self):
        key = self.fault if isinstance(self.fault,str) else '_'.join(self.fault)
        return self.c.name+'_'+key+'_isolate_v1'

    @property
    def family(self):
        return MAP if isinstance(self.c,Adapter) else GATES

    @property
    def limit(self):
        return len(witnesses(self.c,self.fault))

    def spec(self):
        c = self.c
        device = c.spec() if isinstance(c,Adapter) else f"""{c.role}
{c.netlist()}
Compare single stuck-at-0 and stuck-at-1 faults on every listed input and
output pin. Force an input before evaluating any gates. Force an output
only at observation. Internal gate faults are out of scope."""
        goal = ('Distinguish every pair of behaviors among the healthy adapter and all eight single faults.' if self.fault=='all'
                else f'Make the response sequence for {label(self.fault)} different from the healthy response and every other single fault.')
        return f"""# Diagnose {label(self.fault)}
{device}
Inputs in order: {' '.join(c.pins)}
Outputs in order: {' '.join(c.outputs)}

Deliver stimulus.json, a JSON array of 1 to {self.limit} distinct binary strings,
each exactly {len(c.pins)} characters, one per input in the order shown.
At most 1024 ASCII bytes. Patterns are independent. {goal}
For each required pair at least one pattern must yield
a different output vector. Behaviors identical for every possible input
are treated as the same fault. Public and final tests check all rivals.
"""

    def source(self,k):
        require(k in STARTS+('answer','partial','alternate'),'Unsupported start')
        seq = witnesses(self.c,self.fault)
        if k=='generate':
            return '[]\n'
        if k=='extend':
            seq = seq[:1]
        elif k=='partial':
            seq = seq[:-1]
        elif k=='alternate':
            seq = seq[::-1]
        return json.dumps([format(i,f'0{len(self.c.pins)}b') for i in seq])+'\n'


def objects():
    for c in devices():
        table = dictionary(c)
        if isinstance(c,Adapter):
            require(len(set(table.values()))==len(table),'Equivalent map mutants')
            yield Case(c,'all')
            continue
        ranked = sorted((f for f in c.sites if table[f]!=table[None]),
                        key=lambda f:(-len(witnesses(c,f)),label(f)))
        chosen = set()
        for f in ranked:
            if table[f] in chosen or len(witnesses(c,f))<2:
                continue
            chosen.add(table[f])
            yield Case(c,f)
            if len(chosen)==2:
                break

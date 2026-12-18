"""Compose synchronous state with programmable decisions. Search exact observation histories."""
from collections import deque
from dataclasses import dataclass
from itertools import combinations
from functools import lru_cache
import json
from task_families.lin_service import contract, controls, logic, verify
from research.phase_ii.audit import require, fingerprint


# Digit order is the corresponding service input order with reset and state omitted.
COMMANDS = {
    'mailbox': {'receive':'01110','drain':'10000','bad':'01100',
                'foreign':'01010','clear':'00001','exchange':'11110',
                'receive_clear':'01111','drain_clear':'10001'},
    'reply': {'request':'111000','foreign':'110000','abort':'000001',
              'retire':'000110','fail':'000100','retry':'111100',
              'retire_abort':'000111','retire_request':'111110'},
    'notify': {'error':'001100','ack':'100000','masked':'011100',
               'ack_error':'101100','foreign':'001000','good':'001110',
               'overflow':'001111','ack_masked':'111100'},
}
STATE = {'mailbox':('valid','sticky'),'reply':('busy',),'notify':('pending',)}
STEP = {'mailbox':'valid becomes store | (valid & ~remove). sticky becomes alarm_next.',
        'reply':'busy becomes busy_next. valid is an independent external input.',
        'notify':'pending becomes pending_next. Only the capture pulse, not the byte, is observed.'}


def pins(c,state,cmd):
    fixed = dict(zip(STATE[c.kind],state))
    digits = COMMANDS[c.kind][cmd]
    require(len(digits)+len(fixed)+1==len(c.inputs) and set(digits)<={'0','1'},'Wrong pins')
    bits = iter(digits)
    return (0,)+tuple(fixed[k] if k in fixed else int(next(bits)) for k in c.inputs[1:])


def update(c,state,out):
    if c.kind=='mailbox':
        remove,store,new = out
        return int(store or (state[0] and not remove)),new
    return (out[2] if c.kind=='reply' else out[1],)


@lru_cache(maxsize=256)
def decode(c,source):
    return logic.parse(source.encode(),c.inputs,c.outputs)


@dataclass(frozen=True)
class Device:
    c: contract.Contract
    source: str = ''

    def power(self):
        return (0,)*len(STATE[self.c.kind])

    def clock(self,state,cmd):
        b = pins(self.c,state,cmd)
        out = self.c.expected(b)
        if self.source:
            env = dict(zip(self.c.inputs,b))
            out = tuple(logic.evaluate(t,env) for t in decode(self.c,self.source))
        return update(self.c,state,out),out


def transition(devices,node,cmd):
    states,detected = node
    steps = [d.clock(s,cmd) for d,s in zip(devices,states)]
    next_states,outputs = zip(*steps)
    for i,(a,b) in enumerate(combinations(outputs,2)):
        if a!=b:
            detected |= 1<<i
    return (next_states,detected),outputs


def initial(devices):
    return tuple(d.power() for d in devices),0


def mask(devices):
    return (1<<(len(devices)*(len(devices)-1)//2))-1


def search(devices):
    """Reachability over the product of live states and all pairwise trace differences."""
    require(len(devices) in (2,3) and len({d.c for d in devices})==1,'Device mismatch')
    root = initial(devices)
    queue = deque([(root,())])
    seen = {root}
    while queue:
        node,path = queue.popleft()
        if node[1]==mask(devices):
            return path
        for cmd in COMMANDS[devices[0].c.kind]:
            successor,_ = transition(devices,node,cmd)
            if successor not in seen:
                seen.add(successor)
                queue.append((successor,path+(cmd,)))
    return None


def trace(devices,words):
    node = initial(devices)
    for cmd in words:
        node,out = transition(devices,node,cmd)
        yield node,out

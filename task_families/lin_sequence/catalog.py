"""Create a shortest separating sequence task from two confirmed broken policies."""
from .model import (Device, contract, controls, logic, verify, json, require, search,
                    dataclass, COMMANDS, STATE, STEP, combinations, fingerprint, trace, mask)
from research.phase_iii import service_study as study
from research.phase_ii import intervention as v


@dataclass(frozen=True)
class EventCase:
    c: contract.Contract
    names: tuple
    devices: tuple

    @property
    def name(self):
        return self.c.name+'_isolate_'+fingerprint('|'.join(self.names))[:12]

    def spec(self):
        c = self.c
        ext = [k for k in c.inputs[1:] if k not in STATE[c.kind]]
        cmds = '\n'.join(f'{k} {b}' for k,b in COMMANDS[c.kind].items())
        a,b = (d.source for d in self.devices[1:])
        base = c.spec().split('Deliver exactly')[0].split('Every name')[1]
        return f"""# Shortest separating sequence

Design one input sequence for a correct LIN service controller and two
faulty ones, driven together. Each controller starts with its own state
({' '.join(STATE[c.kind])}) zero, before cycle one. No reset during your sequence.
Every name{base}{STEP[c.kind]}
All three outputs are observed at each edge BEFORE updating each controller's
state independently. A difference at any edge distinguishes two histories.
All THREE pairs must be distinguished. Your sequence must have the shortest
possible number of commands among those that achieve this.

Each command takes one cycle. It supplies the following external inputs
in order. State bits are never supplied. All sequences are legal.
{' '.join(ext)}
{cmds}

Implementation A
{a}
Implementation B
{b}
The correct implementation follows the rule above. Edit events.json to a
JSON array of 1 to 8 command names in order (ASCII, at most 256 bytes).
Read both files, test your sequence and explicitly submit.
"""

    def parse(self,raw):
        if len(raw)>256 or not raw.isascii():
            return None
        try:
            seq = json.loads(raw.decode())
        except ValueError:
            return None
        if type(seq) is list and 1<=len(seq)<=8 and all(
                type(x) is str and x in COMMANDS[self.c.kind] for x in seq):
            return seq

    def objective(self,seq):
        final,_ = list(trace(self.devices,seq))[-1]
        if final[1]!=mask(self.devices):
            return 'collision'
        return 'pass' if len(seq)==len(search(self.devices)) else 'long'

    def start(self):
        return json.dumps([next(iter(COMMANDS[self.c.kind]))])+'\n'


def pool():
    bank = {c.name:{k:controls.program(c,k) for k in ('owner','lifecycle','priority','reset')}
            for c in contract.family()}
    for j in (0,1):
        folder = study.ROOT/f'service{j}'
        for r in study.audit(folder,list(study.generate.allocation(j))):
            if r['reward']==0:
                data = v.read(folder/(r['trial']+'.json'))
                bank[r['task']][r['trial']] = data['submission']
    return bank


def choices(c,items):
    """Group behaviorally identical machines under this alphabet before pairing."""
    classes = {'reference':Device(c)}
    skipped = {}
    for name in sorted(items,key=lambda k:(not k.startswith('service-'),k)):
        d = Device(c,items[name])
        same = next((k for k,q in classes.items() if search((d,q)) is None),None)
        if same is not None:
            skipped[name] = same
        else:
            classes[name] = d
    candidates = []
    for a,b in combinations(list(classes)[1:],2):
        case = EventCase(c,(a,b),(classes['reference'],classes[a],classes[b]))
        seq = search(case.devices)
        if seq and 2<=len(seq)<=7:
            require(case.objective(case.parse(case.start().encode()))=='collision','Solved start')
            candidates.append(case)
        else:
            skipped[a+'+'+b] = 'no supported joint test'
    return candidates,skipped


def cases():
    bank = pool()
    for c in contract.family():
        yield from choices(c,bank[c.name])[0]


def frontier(case):
    """Independently compare complete recorded histories for every short sequence."""
    from functools import lru_cache
    from itertools import product
    alphabet = tuple(COMMANDS[case.c.kind])

    @lru_cache(maxsize=None)
    def play(i,seq):
        device = case.devices[i]
        if not seq:
            return device.power(),()
        state,outputs = play(i,seq[:-1])
        new,out = device.clock(state,seq[-1])
        return new,outputs+(tuple(out),)

    depth = len(search(case.devices))
    require(2<=depth<=4,'Out of exhaustive qualification range')
    passed = []
    for n in range(1,depth+1):
        for word in product(alphabet,repeat=n):
            histories = {play(i,word)[1] for i in range(3)}
            if len(histories)==3:
                require(n==depth,'Search missed shorter example')
                passed.append(word)
    require(search(case.devices)==passed[0],'Incorrect first witness')
    play.cache_clear()
    return tuple(passed)


def unique():
    """Equivalent means exactly the same set of accepted command lists within a profile."""
    classes = {}
    for case in cases():
        key = case.c.kind,frontier(case)
        classes.setdefault(key,[]).append(case)
    for (kind,solutions),members in classes.items():
        yield solutions,members

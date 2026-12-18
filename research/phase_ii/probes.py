"""Read the public diagnostic contracts directly, without importing the device or fault generators."""
from collections import Counter
from functools import lru_cache
from itertools import combinations, product
import json
import re

from .audit import fingerprint, require
from .report import STUDY, ck, load


def fifo(depth, kind, state, row):
    queue, error = state
    op, incoming, retired = row
    if op == 4:
        return (), False
    if error:
        return queue, not (kind == 'Clear' and op == 0)
    if op == 3 and kind == 'Reject' and len(queue) == depth:
        return queue, True
    if op in (2, 3):
        if not queue:
            return queue, True
        head = incoming if kind == 'Compare' else queue[0]
        if retired != head and kind != 'Skip':
            return queue, True
        queue = queue[1:]
    if op in (1, 3):
        if len(queue) == depth:
            return queue, True
        queue += (incoming,)
    return queue, False


def register(bank, kind, rows):
    # Work one enabled bit at a time, independent of RTL lane and mask operations.
    words = {a: list(f'{reset:032b}'[::-1]) for a, (_, reset, _) in bank.items()}
    for a, strobe, data in rows:
        rule, _, mask = bank[a]
        word = words[a]
        if rule == 'ro' and kind == 'Allow ordinary':
            rule, mask = 'rw', 2**32-1
        if rule == 'rw' and kind == 'Allow strobed':
            mask = 2**32-1
        for i in range(32):
            lane = i // 8
            if kind == 'Enable':
                lane = 3 - lane
            if kind != 'Treat' and not strobe & (1 << lane):
                continue
            if not mask & (1 << i) or rule == 'ro':
                continue
            if rule == 'w1c' and kind != 'Replace':
                if data & (1 << i):
                    word[i] = '0'
            else:
                word[i] = '1' if data & (1 << i) else '0'
        yield ''.join(word)


def bridge(base, kind, rows):
    for addr, size in rows:
        word = (addr-base) // 4 * 4
        lanes = tuple(i % 4 for i in range(addr, addr+size))
        if kind == 'Toggle':
            word = word ^ 4
        if kind == 'Always':
            lanes = (0, 1, 2, 3)
        if kind == 'Send the aligned':
            word = addr // 4 * 4
        if kind == 'Send the exact':
            word = addr-base
        yield word, lanes


def partition(items):
    # All possible future distinctions depend on equality, not the prior trace values.
    keys = {}
    return tuple(keys.setdefault(x, len(keys)) for x in items)


class Contract:
    def __init__(self, initial):
        text = initial['spec.md']
        self.initial = json.loads(initial['tests.json'])
        self.short = 'shortest legal sequence' in text
        self.isolate = 'pairwise distinct' in text
        self.extend = 'Preserve the original reproducer' in text
        self.trim = 'Only delete' in text
        self.fix = 'Repair the existing diagnostic' in text
        self.kinds = ['legal']
        for fault in re.findall(r'^\d+\. (.+)$', text, flags=re.M):
            matches = [s for s in ('Clear','Reject','Skip','Compare','Toggle','Always',
                        'Send the aligned','Send the exact','Allow ordinary','Enable',
                        'Allow strobed','Treat','Replace') if fault.startswith(s+' ')]
            require(len(matches)==1, 'Unreviewed diagnostic mechanism')
            self.kinds.extend(matches)
        require(len(self.kinds)==len(set(self.kinds))>1, 'Unbound faulty devices')
        self.depth = 0
        self.bank = {}
        self.limit = 8
        if 'FIFO checker' in text:
            self.depth = int(re.search(r'depth-(\d+)', text)[1])
            self.limit = 16
            require(self.kinds[1:]==['Reject','Skip','Compare','Clear'], 'Unsupported FIFO')
        elif 'register bank' in text:
            for a, rule, reset, mask in re.findall(
                    r'\| (\d+) \| (rw|ro|w1c) \| (0x\w+) \| (0x\w+) \|', text):
                self.bank[int(a)] = rule, int(reset,16), int(mask,16)
            require(self.bank, 'Missing words')
        else:
            m = re.search(r'must lie in \[(\d+), (\d+)\)', text)
            self.base, self.end = map(int, m.groups())
            require(self.base%4==0 and 'AHB-Lite' in text,'Unsupported bridge')

    def valid(self, rows):
        if not isinstance(rows,list) or not 1<=len(rows)<=self.limit:
            return False
        for r in rows:
            if not isinstance(r,list) or any(type(n)!=int or n<0 for n in r):
                return False
            if self.depth:
                if len(r)!=3 or r[0]>4 or max(r[1:])>255:
                    return False
            elif self.bank:
                if len(r)!=3 or r[0] not in self.bank or r[1]>15 or r[2]>=2**32:
                    return False
            elif (len(r)!=2 or r[1] not in (1,2,4) or r[0]%r[1] or
                  r[0]<self.base or sum(r)>self.end):
                return False
        if self.extend:
            return rows[:len(self.initial)]==self.initial
        if self.trim:
            it = iter(self.initial)
            return all(r in it for r in rows)
        if self.fix:
            return ([r[0] for r in rows]==[r[0] for r in self.initial] and
                    sum(x!=y for a,b in zip(rows,self.initial) for x,y in zip(a,b))<=1)
        return True

    def step(self, key, row):
        states, groups = key
        new = tuple(fifo(self.depth,k,s,row) for k,s in zip(self.kinds,states))
        return new, partition((g,s[1]) for g,s in zip(groups,new))

    def trace(self, rows):
        n = len(self.kinds)
        key = ((((),False),)*n,(0,)*n)
        for r in rows:
            key = self.step(key,r)
        return key

    def outcome(self, rows):
        if self.depth:
            _, groups = self.trace(rows)
            if self.short:
                return not any(s[1] for s in self.trace_errors(rows)) and groups[1]!=groups[0]
        else:
            driver = register if self.bank else bridge
            groups = partition(tuple(driver(self.bank or self.base,k,rows)) for k in self.kinds)
        return len(set(groups))==len(groups) if self.isolate else groups.count(0)==1

    def trace_errors(self, rows):
        state = (),False
        for row in rows:
            state = fifo(self.depth,'legal',state,row)
            yield state

    def minimum(self):
        if self.trim:
            for n in range(1,len(self.initial)+1):
                if any(self.outcome(x) for x in combinations(self.initial,n)):
                    return n
            raise ValueError('Unsatisfiable reduction')
        if self.short:
            # Each push adds at most one. A full exchange needs depth preceding pushes.
            require(self.outcome([[1,0,0]]*self.depth+[[3,0,0]]),'Unattainable lower bound')
            return self.depth+1
        if self.extend:
            # Complete search to first distinguishing suffix. IDs are only compared
            # for equality. Include every live value and up to two distinct fresh ones.
            frontier = {self.trace(self.initial)}
            for n in range(7):
                if any(len(set(g))==len(self.kinds) for _,g in frontier):
                    return len(self.initial)+n
                if n==6:
                    break
                after = set()
                for key in frontier:
                    used = {i for q,_ in key[0] for i in q}
                    fresh = sorted(set(range(256))-used)[:2]
                    ids = used.union(fresh)
                    for op,x,y in product(range(5),ids,ids):
                        after.add(self.step(key,(op,x,y)))
                frontier = after
            raise ValueError('No minimum established at search limit')
        return None


@lru_cache(None)
def contract(text, start):
    c = Contract({'spec.md':text,'tests.json':start})
    return c,c.minimum()


def predict(initial, text):
    c, minimum = contract(initial['spec.md'],initial['tests.json'])
    if len(text.encode())>1024 or re.search(r'[^0-9,\[\] \t\r\n]',text):
        return 'invalid',None
    try:
        rows = json.loads(text)
    except ValueError:
        return 'invalid',None
    if not c.valid(rows):
        return 'invalid',None
    if not c.outcome(rows):
        return 'behavior',0
    if minimum is not None and len(rows)!=minimum:
        require(len(rows)>minimum,'Counterexample to minimum')
        return 'length',0
    return 'pass',1


def review():
    for r in load()[0]:
        if r['file']!='tests.json' or not r['submitted']:
            continue
        rec = ck.read(STUDY/'training'/(r['trial']+'.json'))
        require(fingerprint(rec['submission'])==r['source'] and
                fingerprint(rec['initial']['spec.md'])==r['spec'] and
                fingerprint(rec['initial']['tests.json'])==r['initial'],'File drift')
        label, value = predict(rec['initial'],rec['submission'])
        yield dict(trial=r['trial'],task=r['task'],original=r['reward'],outcome=label,
                   source=r['source'],review=value,agree=value==r['reward'])


def tested(z):
    current = z['initial']['tests.json']
    for event in z['trace']:
        if not event['executed']:
            continue
        action = event['action']
        if action['tool']=='edit':
            current = action['content']
        if action['tool']=='test':
            index = event['action_index']
            result = z['public'][f'public-{index:02d}']
            require(fingerprint(current)==result['source_sha256'], 'Public version drift')
            reason,value = predict(z['initial'],current)
            yield dict(action=index, result=reason, original=result['category'],
                       agree=result['reward']==value and
                       result['category']=={None:'invalid_submission',0:'insufficient_detection',
                                            1:'pass'}[value])


def public_review():
    for r in load()[0]:
        if r['file']=='tests.json':
            branch = 'training' if r['reviewed'] else 'interruptions'
            z = ck.read(STUDY/branch/(r['trial']+'.json'))
            checked = list(tested(z))
            require(len(checked)==len(z['public']),'Missing test')
            for step in checked:
                yield dict(trial=r['trial'],**step)


def reductions(rows):
    """Do not offer deletion to a global minimum unless it is reachable from this start."""
    for z in rows:
        if z['outcome']!='length':
            continue
        doc = ck.read(STUDY/'training'/(z['trial']+'.json'))
        t = doc['initial']
        c,n = contract(t['spec.md'],t['tests.json'])
        seq = json.loads(doc['submission'])
        legal = hits = 0
        for candidate in combinations(seq,n):
            short = list(candidate)
            if c.valid(short):
                legal += 1
                hits += c.outcome(short)
        yield dict(trial=z['trial'],start=len(seq),minimum=n,legal=legal,hits=hits)


def summary():
    rows = list(review())
    public = list(public_review())
    return dict(tasks=len({z['task'] for z in rows}),files=len({z['source'] for z in rows}),
                reduction=list(reductions(rows)),terminal=Counter(z['outcome'] for z in rows),
                public=Counter(z['result'] for z in public),
                discrepancies=[z for z in rows+public if not z['agree']])


if __name__=='__main__':
    print(json.dumps(summary(),indent=2))

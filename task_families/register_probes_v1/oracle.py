"""Distinguish fault detection from diagnosis on a bounded APB register bank."""
import json
import re

DEVICES = ('legal', 'alternate', 'replace', 'clear', 'lanes', 'joint')
GOALS = ('detect','isolate')
ROLES = ('public','terminal','heldout')


def parse(raw):
    if len(raw) > 512:
        raise ValueError('Oversize test')
    try:
        rows = json.loads(raw.decode('utf-8'))
    except RecursionError as exc:
        raise ValueError('Invalid test') from exc
    if not isinstance(rows,list) or not 1 <= len(rows) <= 2:
        raise ValueError('One or two probes required')
    for row in rows:
        if (not isinstance(row,list) or len(row) != 4
                or any(type(n) is not int or not 0 <= n < limit
                       for n,limit in zip(row,(16,2**32,16,2**32)))):
            raise ValueError('Expected two strobe and data pairs')
    return rows


def predict(row, device):
    """Independent bit-by-bit specification, without RTL mask expressions."""
    if device not in DEVICES:
        raise ValueError('Unknown device')
    words = []
    for index, (word, mask) in enumerate(((0xa5a55a5a,0xa50000a5), (0xffffffff,0x01010101))):
        strobe, data = row[index*2:index*2+2]
        for bit in range(32):
            byte = bit//8
            if index == 0 and device in ('lanes','joint'):
                byte = 3-byte
            if not ((strobe >> byte) & (mask >> bit) & 1):
                continue
            clear = device != 'clear' if index else device in ('replace','joint')
            if data & (1<<bit):
                word = word & ~(1<<bit) if clear else word | (1<<bit)
            elif not clear:
                word &= ~(1<<bit)
        words.append(word)
    return tuple(words)


def score(rows, goal, observations):
    if goal not in GOALS:
        raise ValueError('Unqualified goal')
    expected = [[predict(row, dev) for dev in DEVICES] for row in rows]
    if not rows or observations != expected:
        raise ValueError('Execution and independent device ledger disagree')
    signatures = list(zip(*observations))
    if signatures[0] != signatures[1]:
        raise ValueError('Legal implementations disagree')
    hits = [s != signatures[0] for s in signatures[2:]]
    distinct = len(set(signatures))
    passed = all(hits) and (goal == 'detect' or distinct == len(DEVICES)-1)
    return dict(reward=int(passed), category='pass' if passed else 'insufficient_detection',
                verification_complete=True, detected=sum(hits), distinct_signatures=distinct,
                checked=len(rows)*len(DEVICES)*4)


def audit(log, rows, goal, role):
    if role not in ROLES or re.search(r'^PB_ERROR|^Fatal|^Error-',log,re.M):
        raise ValueError('Unreliable execution')
    lines = [s for s in log.splitlines() if s.startswith('PB_')]
    actual = []
    for i in range(len(rows)):
        block = []
        for j in range(len(DEVICES)):
            record = lines[len(block)+i*len(DEVICES)] if len(lines)>j+i*len(DEVICES) else ''
            match = re.fullmatch(r'PB_OBS %d %d ([0-9a-f]{8}) ([0-9a-f]{8})' % (i,j),record)
            if not match:
                raise ValueError('Missing, unordered or unknown observation')
            block.append(tuple(int(n,16) for n in match.groups()))
        actual.append(block)
    if lines[len(rows)*len(DEVICES):] != ['PB_DONE %d %d' % (ROLES.index(role),len(rows)*4)]:
        raise ValueError('Incomplete execution')
    return score(rows,goal,actual)

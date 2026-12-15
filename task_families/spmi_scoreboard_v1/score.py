"""Bounded scoreboard expressions and an independent byte ledger for SPMI readback."""
from collections import Counter
import re
from pathlib import Path
from task_families.repair_conditions_v2 import require

INDEX = r"\{\s*(?:target|4'h0)\s*,\s*(?:base_addr\s*\+\s*offset|offset\s*\+\s*base_addr|base_addr|offset)\s*\}"
COMPARE = r"(?:observed\s*(?:!=|==)\s*expected|expected\s*(?:!=|==)\s*observed)"
TERM = rf"(?:!?known|!?reading|1'b[01]|{COMPARE})"
RULE = re.compile(rf"\s*assign\s+slot\s*=\s*{INDEX}\s*;\s*assign\s+alarm\s*=\s*{TERM}(?:\s*&&\s*{TERM}){{0,2}}\s*;\s*", re.ASCII)


def parse(raw):
    require(len(raw)<=256 and raw.isascii() and RULE.fullmatch(raw.decode('ascii')), 'Out of scope')
    return raw


def schedule(rows, *, challenge_unknown=True):
    # Introduce independent read corruptions after capture. Writes are never changed.
    # Probe every known byte twice, once correct and once with one bit flipped.
    events = []
    for read,target,base,offset,value,previous in rows:
        require(0<=target<16 and 0<=base<=base+offset<256 and 0<=value<256 and read in (0,1), 'Wire range')
        known = previous is not None
        require(not read or not known or previous==value, 'Observed data disagrees with prior write')
        events.append((read,target,base,offset,value,known,0))
        # A new scoreboard has no power-on guarantees. The vendor exercise
        # returns zero on unwritten bytes. Probe the complementary value too.
        if read and not known and challenge_unknown:
            events.append((read,target,base,offset,value ^ 255,False,0))
        if read and known:
            events.append((read,target,base,offset,value ^ (1 << (offset%8)),known,1))
    return events


def render(raw, events):
    vectors = ''.join('%x%x%02x%02x%02x\n'%r[:5] for r in events)
    tb = Path(__file__).with_name('tb.sv.in').read_bytes()
    return tb.replace(b'@N@',str(len(events)).encode()).replace(b'@BODY@',parse(raw)), vectors.encode()


def audit(log, events):
    lines = [s for s in log.splitlines() if s.startswith('PB_')]
    require(not re.search(r'^(?:Fatal|Error-|Error:|Warning-\[\$readmem)',log,re.M)
            and len(lines)==len(events)+1 and lines[-1]==f'PB_DONE {len(events)}','Incomplete run')
    stats = Counter(slot_errors=0, known_errors=0, missed=0, false_alarms=0)
    for n,(read,t,b,o,v,known,error) in enumerate(events):
        match = re.fullmatch(r'PB_BYTE (\d+) ([0-9a-f]+) ([0-9a-f]+) ([01]) ([01])',lines[n])
        require(match is not None and int(match[1])==n
                and int(match[2],16)==(read<<28 | t<<24 | b<<16 | o<<8 | v), 'Wrong replayed byte')
        stats['slot_errors'] += int(int(match[3],16) != (t*256+b+o))
        stats['known_errors'] += int(int(match[4])!=known)
        stats['missed'] += int(error==1 and match[5]=='0')
        stats['false_alarms'] += int(error==0 and match[5]=='1')
        stats['corruptions'] += error
        stats['unknown_reads'] += int(read and not known)
        stats['rewrites'] += int(not read and known)
        stats['known_good_reads'] += int(read and known and not error)
    require(min(stats[k] for k in ('corruptions','unknown_reads','rewrites','known_good_reads'))>0
            and stats['corruptions']==stats['known_good_reads'], 'Insufficient coverage')
    reward = int(not any(stats[k] for k in ('slot_errors','known_errors','missed','false_alarms')))
    return dict(stats,checked=len(events),verification_complete=True,reward=reward,
                category='pass' if reward else 'transaction_mismatch')

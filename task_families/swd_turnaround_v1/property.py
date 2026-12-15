"""Check both SWD direction changes, including reset cancellation and non-vacuity."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import re
from types import FunctionType

from task_families.serial_assertions_v1 import bank as prior, property as serial
from verification_resources.swd_turnaround_v1 import capture
from verification_resources.swd_turnaround_v1.capture import HOME, ROOT, require, read, sha

GOAL = 'turnaround_oe'
ATOM = r"(?:!?\s*(?:park|last|oe|line_bit|1'b[01]))"
TERM = rf"{ATOM}(?:\s*(?:==|!=|&&|\|\|)\s*{ATOM})?"
SIDE = rf"(?:{TERM}|\(\s*{TERM}\s*\))"
RULE = re.compile(rf"\s*({SIDE})\s*(\|->|\|=>)\s*({SIDE})\s*;?\s*",re.ASCII)


def parse(raw):
    require(len(raw)<=200 and raw.isascii(),'Invalid property size or encoding')
    found = RULE.fullmatch(raw.decode())
    require(found is not None,'Expected a bounded implication')
    return serial.Rule(*found.groups())


def samples(folder,selector):
    # Rebuild the capture from the original authenticated host run.
    root = folder/'evidence'
    info = read(capture.PROOF)
    require(sha(folder/'evidence.tgz')==info['archive'] and info['plan']==sha(capture.PLAN),
            'Changed capture')
    packets = capture.decode((root/'grade/simulation.log').read_text())
    require(info['pins']==sha256(json.dumps(packets,separators=(',',':')).encode()).hexdigest(),
            'Unknown capture bytes')
    order = read(selector)
    require(len(order)==len(packets)==48 and all(type(v) is int for v in order)
            and sorted(order)==list(range(48)),'Not a disjoint partition')
    bank = {}
    for i,role in enumerate(('public','terminal','heldout')):
        idx = order[16*i:16*(i+1)]
        seq = [packets[n] for n in idx]
        require(len({p[37][2] for p in seq})==2,'Missing parity polarity')
        commitment = sha256(json.dumps([info['pins'],idx]).encode()).hexdigest()
        bank[role] = dict(frames=seq,evidence=commitment)
    return bank


def schedule(packets,kind):
    require(kind==GOAL and len(packets)==16,'Incomplete replay')
    rows = [(1,0,0,0)]
    hits,failures = [],[]
    for packet in packets:
        require(len(packet)==39 and [x[0] for x in packet]==[0,0]+[1]*36+[0],'Invalid target envelope')
        for mode in ('as_recorded','early','late','both'):
            first = len(rows)
            for pos,(oe,host,line) in enumerate(packet):
                if pos in (0,37):
                    hits.append(len(rows))
                if (pos==1 and mode in ('early','both')) or (pos==38 and mode in ('late','both')):
                    oe = 1
                    failures.append(len(rows))
                rows.append((0,int(pos==0),oe+2*line,int(pos==37)))
            require(len(rows)==first+39,'Truncated read')
            rows.append((0,0,1,0))
        # A pending check must be cancelled even when OE is high on the reset sample.
        for pos in [0,37]:
            oe,_,line = packet[pos]
            hits.append(len(rows))
            rows.extend([(0,int(pos==0),oe+2*line,int(pos==37)),(1,0,1,0),(0,0,1,0)])
    # Synthetic independence challenge at the checker boundary. All combinations
    # of line level and target enable at a marker and at the following gap.
    # This challenges accidental reliance on the pulled-up undriven bus.
    for park,last in ((1,0),(0,1)):
        for current in range(4):
            for next_sample in range(4):
                hits.append(len(rows))
                rows.append((0,park,current,last))
                if next_sample & 1:
                    failures.append(len(rows))
                rows.append((0,0,next_sample,0))
    rows.append((1,0,0,0))
    return rows,hits,failures


def render(rule,rows):
    body = serial.render(rule,rows)
    return body.replace(b'int tick=-1;',b'''wire park=valid, last=parity, oe=data[0], line_bit=data[1];
  int tick=-1;''')


def sources():
    own = Path(__file__).resolve()
    return {**prior.sources(),str(own.relative_to(ROOT)):sha(own),
            str(capture.PROOF.relative_to(ROOT)):sha(capture.PROOF)}


# Load the serial verifier in a private module namespace. The original UART/SPMI
# runtime retains its parser and schedules even when both are used in one process.
spec = spec_from_file_location(prior.__name__+'_turnaround',prior.__file__)
base = module_from_spec(spec)
spec.loader.exec_module(base)
base.schedule,base.parse,base.render,base.sources = schedule,parse,render,sources
base.audit = FunctionType(serial.audit.__code__,dict(serial.audit.__globals__,schedule=schedule))
replay = base.replay


class Grader(base.Grader):
    def __init__(self,config,folder,selector):
        self.transport = base.ShortJob(config)
        self.goal = GOAL
        self.hashes = sources()
        self.bank = samples(folder,selector)

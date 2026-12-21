"""A waveform must exercise the specified receiver AND expose single-policy changes."""
from dataclasses import dataclass,replace
import json
from research.phase_ii.audit import require
from task_families.framed_capture import design,score

AUDIO = design.AUDIO
STARTS = ('generate','extend')
LEGAL = ('reference','alternate')
FAULTS = ('no_gap','short','no_conflict')


@dataclass(frozen=True)
class Job:
    device: design.Receiver

    @property
    def name(self):
        return self.device.name.replace('_design_v1','_coverage_v1')

    @property
    def family(self):
        return self.device.family

    @property
    def limit(self):
        return 10 if self.family==AUDIO else 28

    def peers(self):
        orig = self.device.mode.split('_')
        for mode in design.profiles(self.family):
            if sum(a!=b for a,b in zip(orig,mode.split('_'),strict=True))==1:
                yield replace(self.device,mode=mode)

    def spec(self):
        body = self.device.spec().split('Implement the complete receiver.')[1].split('Deliver one')[0]
        if self.family==AUDIO:
            instructions = """Each row is WS_BYTE DATA_BYTE TAKE CLEAR GAP. A line sends eight valid
bits MSB first from each of WS_BYTE and DATA_BYTE in parallel. TAKE and
CLEAR apply only on that line's last valid bit. GAP=1 inserts one invalid
all-zero sample right before the fourth bit of this line.
Reach a cycle showing lost=1 and, at least once, publish a pair on
the very edge that consumes a previously full mailbox.
The three neighbors individually toggle current vs preceding valid ws,
retaining vs replacing an unread pair, or clear vs loss priority."""
        else:
            instructions = """Each row is PIXEL SOF EOL GAP, one valid pixel. GAP=1 inserts
one invalid all-zero sample right before this pixel. Trigger bad_line
and finish a complete frame (not necessarily in that order).
The three neighbors individually toggle restart vs ignore when sof
interrupts an active frame, sum vs XOR reduction, or cancel vs line retry."""
        return f"""# Coverage target / {self.family} / {self.device.mode}
Deliver stimulus.json only, a JSON array of 1 to {self.limit} rows. Each row
is an array of unsigned decimal integers. Maximum file size 2048 ASCII bytes. Byte and pixel values 0..255. All other fields are 0 or 1.
An initial reset cycle and a trailing invalid zero cycle are automatic.
Include a GAP within a line of eight bits for audio or during an active frame for video.
{instructions}
Also distinguish each neighbor: for each there must be at least one
sample with a different output (any bit) from the target, starting all
devices in reset and applying exactly the same pins. The budget counts
rows, not clocks. Public and final tests check all goals.
Target behavior:
{body}"""

    def source(self,k):
        require(k in LEGAL+FAULTS+STARTS,'Unknown trace')
        if k=='generate':
            return '[]\n'
        if self.family==AUDIO:
            ws = (0,255) if self.device.mode.startswith('direct') else (1,254)
            rows = [[ws[i%2],20+i+int(k=='alternate'),int(i==7),
                     int(i==3 and k!='no_conflict'),int(i==0)] for i in range(8)]
            cut = 2 if k=='extend' else 6
        else:
            rows = [[11+i+int(k=='alternate'),int(i==0),int(i%5==4),int(i==2)] for i in range(15)]
            rows += [[8,i==0 or (i==1 and k!='no_conflict'),i in (4,5),0] for i in range(6)]
            cut = 4 if k=='extend' else 19
        if k in ('extend','short'):
            rows = rows[:cut]
        if k=='no_gap':
            for row in rows:
                row[-1] = 0
        return json.dumps([list(map(int,row)) for row in rows])+"\n"


def parse(job,data):
    require(len(data)<=2048 and data.isascii(),'Invalid file')
    try:
        rows = json.loads(data.decode('ascii'))
    except RecursionError as e:
        raise ValueError('Malformed nesting') from e
    require(type(rows) is list and 0<len(rows)<=job.limit,'Wrong trace length')
    bits = (255,255,1,1,1) if job.family==AUDIO else (255,1,1,1)
    for row in rows:
        require(type(row) is list and len(row)==len(bits) and
                all(type(x) is int and 0<=x<=top for x,top in zip(row,bits)),'Bad fields')
    return rows


def expand(job,rows):
    audio = job.family==AUDIO
    zero = (0,)*(6 if audio else 5)
    yield (1,)+zero[1:]
    for row in rows:
        if audio:
            ws,data,take,clear,gap = row
            for j in range(7,-1,-1):
                if j==4 and gap:
                    yield zero
                yield 0,1,(ws>>j)&1,(data>>j)&1,int(j==0 and take),int(j==0 and clear)
        else:
            pixel,sof,eol,gap = row
            if gap:
                yield zero
            yield 0,1,sof,eol,pixel
    yield zero


def classify(job,seq):
    target = list(score.predict(job.device,seq))
    events = list(zip(seq,target,strict=True))
    if job.family==AUDIO:
        goals = [any(y[1] for x,y in events),any(y[0] and y[3] and x[4] for x,y in events)]
        gaps = [i for i,(x,y) in enumerate(events) if not x[0] and not x[1] and i<len(seq)-1]
    else:
        goals = [any(y[1] for x,y in events),any(y[2] for x,y in events)]
        gaps = [i for i,(x,y) in enumerate(events) if not x[1] and y[0] and i<len(seq)-1]
    profiles = [job.device,*job.peers()]
    require(len(profiles)==4,'Not a three-axis contract')
    divergent = [next((i for i,(y,z) in enumerate(zip(target,score.predict(q,seq),strict=True))
                       if y!=z),None) for q in profiles[1:]]
    return dict(events=goals,pauses=gaps,first_differences=divergent,
                covered=all(goals) and bool(gaps) and None not in divergent)


def objects():
    for c in design.objects():
        if not c.observer:
            yield Job(c)

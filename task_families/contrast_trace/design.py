"""One-bit counterfactuals over two cycle-accurate devices and their observers."""
from dataclasses import dataclass
from functools import lru_cache
import json

from research.phase_v import rule_pairs as rp
from research.phase_iv6.coverage import require

VERSION = 'contrast-trace-v1'
STARTS = ('locate','reduce','generate')
LIMIT = 96


@dataclass(frozen=True)
class Pair:
    bank: object
    devices: tuple
    observers: tuple
    parents: tuple

    @property
    def inputs(self):
        return self.devices[0].inputs

    @property
    def outputs(self):
        return self.devices[0].outputs

    def traces(self,seq):
        steps = self.bank.engine.Grade(self.devices[0]).steps
        def trace(p):
            result = tuple(tuple(map(int,row)) for row in steps.predict(p,seq))
            require(len(result)==len(seq),'Truncated model trace')
            return result
        return tuple(trace(p) for p in self.devices)

    def first(self,seq):
        a,b = self.traces(seq)
        return next((i for i,(x,y) in enumerate(zip(a,b,strict=True)) if x!=y),None)

    def reset(self):
        return (1,)+(0,)*(len(self.inputs)-1)

    def seed(self):
        p = self.devices[0]
        steps = self.bank.engine.Grade(p).steps
        raw = (steps.drivers(p,'public') if self.bank.stem=='supervisors'
               else steps.drivers(p,*steps.STAGES['public']))
        seq = tuple(tuple(map(int,row)) for row in raw)
        end = self.first(seq)
        require(end and seq[0][0],'Missing positive history')
        start = max(i for i in range(end) if seq[i][0])
        seq = (self.reset(),)+seq[start+1:end+1]
        require(self.first(seq)==len(seq)-1,'Unstable reset')
        return seq


@lru_cache(maxsize=1)
def pairs():
    data = rp.release.DATA/'results/rule-pairs.jsonl'
    index = {}
    for row,(bank,p,q) in zip(rp.consume.authenticated(data,rp.PIN),rp.pairs(),strict=True):
        require([p.name,q.name]==row['tasks'] and p.observer==q.observer and
                row['specs']==[rp.fingerprint(rp.prompt(d)) for d in (p,q)],'Source drift')
        key = tuple(name.replace('_scoreboard_v1','_design_v1') for name in row['tasks'])
        entry = index.setdefault(key,{})
        require(p.observer not in entry,'Duplicate role')
        entry[p.observer] = bank,(p,q),row
    result = []
    for roles in index.values():
        bank,ds,d = roles[False]
        other,obs,o = roles[True]
        require(bank==other and ds[0].inputs[0]==(1,'rst') and
                all(p.inputs==ds[0].inputs and p.outputs==ds[0].outputs for p in ds+obs),
                'Incompatible interface')
        result.append(Pair(bank,ds,obs,tuple(d['problems']+o['problems'])))
    return tuple(result)


def remove(seq,i):
    return seq[:i]+seq[i+1:]


def flip(seq,i,j,k):
    row = seq[i]
    changed = row[:j]+(row[j]^(1<<k),)+row[j+1:]
    return seq[:i]+(changed,)+seq[i+1:]


def reduce_rows(pair,seq,reverse=False):
    """Delete one cycle at a time, preserving the distinguishing final edge."""
    while True:
        positions = range(1,len(seq))
        for i in reversed(positions) if reverse else positions:
            cut = remove(seq,i)
            end = pair.first(cut)
            if end is not None:
                seq = cut[:end+1]
                break
        else:
            return seq


def edits(pair,seq):
    for i,row in enumerate(seq[1:],1):
        for j,(width,_) in enumerate(pair.inputs[1:],1):
            for k in range(width):
                if row[j]>>k&1:
                    yield i,j,k


def witness(pair,seq,reverse=True):
    for i,j,k in sorted(edits(pair,seq),reverse=reverse):
        if pair.first(flip(seq,i,j,k)) is None:
            return i,j,k
    raise ValueError('No single-bit negative twin')


def rules(device):
    body = rp.prompt(device).split('\n',1)[1]
    for marker in ('Deliver','Submit','Use plain RTL'):
        body = body.partition(marker)[0]
    require('module target' not in body and 'target.sv' not in body and body.strip(),'Bad behavioral extract')
    return body.strip()


def compact(x):
    return json.dumps(x,separators=(',',':'))


@dataclass(frozen=True)
class Job:
    pair: Pair
    mode: str
    given: tuple

    @property
    def family(self):
        return self.pair.devices[0].family

    @property
    def name(self):
        return 'probe_'+self.pair.devices[0].name+'_'+self.mode

    def source(self,origin=None):
        require(origin is None or origin==self.mode,"Wrong start")
        return compact(dict(rows=self.given,pin='',a=0,b=0,clear=[0,'',0]))+'\n'

    def spec(self):
        def fmt(shape):
            return ', '.join(f'{name}[{w}]' for w,name in shape)
        condition = {
            'locate':'Keep rows exactly as supplied.',
            'reduce':('Keep a subsequence of the supplied rows. Deleting any one non-reset row from '
                      'your result must eliminate ALL differences, including earlier ones. '
                      'A global shortest sequence is not required.'),
            'generate':'Construct the entire sequence yourself.'}[self.mode]
        a,b = map(rules,self.pair.devices)
        return f"""Verify two hardware policies. Deliver stimulus.json only (ASCII, up to 24000 bytes).
{condition}
Keys exactly rows, pin, a, b, clear. Use unsigned JSON integers, no booleans.
rows is an array of 2 to {LIMIT} cycles including reset. Each row contains all inputs in
this order (brackets indicate widths in bits): {fmt(self.pair.inputs)}.
First row rst=1, other fields zero. All later rows rst=0. All other input values
within each width are allowed. Sample outputs immediately before each rising edge.
Output names and widths: {fmt(self.pair.outputs)}.
A and B must agree on all outputs before the final row. On that row, name one
differing output in pin and give its exact A and B values in a and b.
clear is [row index, input name, bit index] (indices from zero, bit 0 is LSB).
Clearing this one set bit of a non-reset input must make ALL output observations
identical across the entire trace. Use the LATEST row allowing such a clear.
If several bits on that row work, any is accepted. Do not apply the clear in rows.

Policy A
{a}

Policy B
{b}
"""


@lru_cache(maxsize=1)
def objects():
    jobs = []
    for pair in pairs():
        seed = pair.seed()
        short = reduce_rows(pair,seed)
        require(2<=len(short)<=len(seed)<=LIMIT,'Seed outside scope')
        jobs.append(Job(pair,'locate',short))
        if len(short)<len(seed):
            jobs.append(Job(pair,'reduce',seed))
        jobs.append(Job(pair,'generate',()))
    return tuple(jobs)


def unique(items):
    result = dict(items)
    require(len(items)==len(result),'Duplicate key')
    return result


def parse(job,raw):
    require(len(raw)<=24000 and raw.isascii(),'Invalid file')
    try:
        data = json.loads(raw,object_pairs_hook=unique)
    except RecursionError as e:
        raise ValueError('Excessive nesting') from e
    require(type(data) is dict and set(data)=={'rows','pin','a','b','clear'},'Fields')
    rows = data['rows']
    p = job.pair
    require(type(rows) is list and 2<=len(rows)<=LIMIT,'Length')
    for row in rows:
        require(type(row) is list and len(row)==len(p.inputs) and
                all(type(x) is int and 0<=x<1<<w for x,(w,_) in zip(row,p.inputs)),'Bus value')
    seq = tuple(map(tuple,rows))
    require(seq[0]==p.reset() and all(not row[0] for row in seq[1:]),'Reset')
    outputs = {name:i for i,(_,name) in enumerate(p.outputs)}
    require(type(data['pin']) is str and data['pin'] in outputs,'Pin')
    idx = outputs[data['pin']]
    for k in ('a','b'):
        require(type(data[k]) is int and 0<=data[k]<1<<p.outputs[idx][0],'Answer width')
    change = data['clear']
    require(type(change) is list and len(change)==3,'Clear')
    i,name,k = change
    inputs = {name:j for j,(_,name) in enumerate(p.inputs) if j}
    require(type(i) is type(k) is int and 0<i<len(seq) and type(name) is str and name in inputs,'Event')
    j = inputs[name]
    require(0<=k<p.inputs[j][0] and (seq[i][j]>>k)&1,'Not a set bit')
    return seq,idx,(data['a'],data['b']),(i,j,k)


def answer(job,seq):
    p = job.pair
    a,b = (t[-1] for t in p.traces(seq))
    idx = next(j for j,(x,y) in enumerate(zip(a,b)) if x!=y)
    i,j,k = witness(p,seq)
    return dict(rows=seq,pin=p.outputs[idx][1],a=a[idx],b=b[idx],clear=[i,p.inputs[j][1],k])


def classify(job,parsed):
    seq,col,values,(i,j,k) = parsed
    pair = job.pair
    changed = flip(seq,i,j,k)
    a,b = pair.traces(seq)
    stream = iter(job.given)
    subset = job.mode!='reduce' or all(row in stream for row in seq)
    fixed = job.mode!='locate' or seq==job.given
    result = dict(allowed=subset and fixed,quiet=a[:-1]==b[:-1],distinct=a[-1][col]!=b[-1][col],
                  predicted=(a[-1][col],b[-1][col])==values,neutral=pair.first(changed) is None)
    traces = [seq,changed]
    # Keep all checked histories so that an alternate simulator can challenge
    # the shadow model, including rejected edits and deletion checks.
    if all(result.values()):
        result['latest'] = True
        for x,y,z in edits(pair,seq):
            if x>i:
                traces.append(flip(seq,x,y,z))
                if pair.first(traces[-1]) is None:
                    result['latest'] = False
                    break
        if job.mode=='reduce':
            result['irreducible'] = True
            for t in range(1,len(seq)):
                traces.append(remove(seq,t))
                if pair.first(traces[-1]) is not None:
                    result['irreducible'] = False
                    break
    return result,traces


def calibration(pair):
    """Frozen public history and all set-bit neighbours. No hidden test schedules."""
    seed = pair.seed()
    short = reduce_rows(pair,seed)
    other = reduce_rows(pair,seed,True)
    histories = {}
    for seq in (seed,short,other):
        histories[seq] = None
        for i,j,k in edits(pair,seq):
            histories[flip(seq,i,j,k)] = None
        for i in range(1,len(seq)):
            histories[remove(seq,i)] = None
    return list(histories)


def example(job):
    seq = reduce_rows(job.pair,job.pair.seed())
    return answer(job,seq)

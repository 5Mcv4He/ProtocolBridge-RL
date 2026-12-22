"""Generate matched instruments from failed development submissions only."""
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
import json

from research.phase_iv6.coverage import require
from research.phase_v import pin_faults as study
from research.phase_v.semantics import key
from task_families.contrast_trace.design import pairs, compact

VERSION = 'checker-escape-v1'
PARENTS = 'dfd4058bfa7d45a6a399b1f209d6645ec6b79beaa405bb500888997bea445745'


def extract():
    groups = defaultdict(list)
    for r in study.consume.authenticated(study.DATA/'parents.jsonl',PARENTS):
        groups[r['task'],r['start']].append(r)
    def label(r):
        return r['cycle'],r['pin'],r['bit']
    def order(pair):
        a,b = pair
        return (a['pin']==b['pin'],a['bit']==b['bit'],a['source'],b['source'])
    for rows in groups.values():
        options = combinations(sorted(rows,key=lambda x:x['source']),2)
        subset = [p for p in options if label(p[0])!=label(p[1]) and p[0]['source']!=p[1]['source']]
        if subset:
            yield min(subset,key=order)


def sources(selected):
    wanted = {r['trial']:r for pair in selected for r in pair}
    result = {}
    for window,doc in study.diversity.documents(study.rp.release.DATA,dict(
            study.V.validate()[0]['scope'],manifest=study.V.manifest,
            formal_index=study.rp.release.FORMAL.relative_to(study.rp.release.DATA),
            extra_index=study.rp.release.EXTRA.relative_to(study.rp.release.DATA))):
        t = doc['slot']['trial']
        if t in wanted:
            r = wanted[t]
            require(t not in result and doc['slot']['task']==r['task'] and doc['audit']['reward']==0
                    and study.rp.fingerprint(doc['submission'])==r['source'],'Parent mismatch')
            result[t] = doc['submission']
    require(result.keys()==wanted.keys(),'Incomplete enrollment')
    return result


@dataclass(frozen=True)
class Job:
    bank: object
    device: object
    observer: object
    base: tuple
    parents: tuple
    codes: tuple
    side: int

    @property
    def family(self):
        return self.device.family

    @property
    def name(self):
        return 'escape_'+self.group()[:16]+'_'+'AB'[self.side]

    def group(self):
        return key(VERSION,self.device.name,[r['source'] for r in self.parents],self.base)

    def spec(self):
        d = self.device
        rows = '\n'.join(f'{i} {compact(x)} {compact(y)}' for i,(x,y) in enumerate(self.base))
        return f"""Qualify checker {'AB'[self.side]} against a recorded hardware transaction.
Each monitor predicts the device pins and should assert bad exactly on a discrepancy.
The two monitors below are separate implementations, not a combined module.
Use the indicated checker only. All rows are correct observations. Apply the rows
in order. Sample immediately BEFORE each rising edge of clk, including reset.
Find its FIRST false alarm on this clean trace. At that same cycle only,
invert exactly one observed output bit so that the faulty checker stays silent
through that cycle. Earlier samples and all true device inputs are unchanged.
A correct checker must detect your change. Nothing after this cycle is graded.
Submit stimulus.json with exactly three fields: cycle (zero-based integer),
pin (observed name including got_), bit (zero-based integer, LSB is 0).
Rows are cycle, input values, observed values. Unsigned decimal, in port order.
Inputs (width, name): {compact(d.inputs)}
Observations (width, name): {compact([(w,'got_'+k) for w,k in d.outputs])}
{rows}

Checker A
{self.codes[0]}
Checker B
{self.codes[1]}"""

    def source(self,origin='probe'):
        require(origin=='probe','Unknown artifact')
        return '{"cycle":0,"pin":"","bit":0}'

    def answer(self,side=None):
        r = self.parents[self.side if side is None else side]
        return dict(cycle=r['cycle']-r['start'],pin='got_'+r['pin'],bit=r['bit'])


def objects():
    selected = list(extract())
    texts = sources(selected)
    index = {o.name:(pair.bank,d,o) for pair in pairs()
             for d,o in zip(pair.devices,pair.observers,strict=True)}
    for parents in selected:
        a,b = parents
        bank,d,o = index[a['task']]
        codes = tuple(texts[r['trial']] for r in parents)
        require(all(not bank.engine.Grade(o).policy(src) for src in codes),'Ineligible monitor')
        rows = study.driver(bank,o)
        # Fixed length where possible; no truncation at the last required answer.
        base = tuple(rows[a['start']:a['start']+24])
        require(base[0][0][0] and a['start']+len(base)>max(a['cycle'],b['cycle']),'Incomplete prefix')
        for side in range(2):
            yield Job(bank,d,o,base,parents,codes,side)


def parse(job,raw):
    def unique(items):
        require(len(items)==len(dict(items)),'Duplicate field')
        return dict(items)
    require(0<len(raw)<=512 and raw.isascii(),'Invalid payload')
    try:
        row = json.loads(raw,object_pairs_hook=unique)
    except RecursionError as exc:
        raise ValueError('Malformed JSON') from exc
    sizes = {'got_'+k:w for w,k in job.device.outputs}
    require(type(row) is dict and set(row)=={'cycle','pin','bit'} and
            type(row['cycle']) is int and 0<=row['cycle']<len(job.base) and
            type(row['pin']) is str and row['pin'] in sizes and type(row['bit']) is int and
            0<=row['bit']<sizes[row['pin']],'Invalid probe')
    return row

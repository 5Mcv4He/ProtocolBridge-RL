"""Replay a SAT witness through the complete queue and fixed serializer."""
import argparse
import itertools
import json
from pathlib import Path

from . import queue_prefix as q
from .audit import fingerprint,require
from .challenge import simulate,bench
from .study import ROOT,review
from task_families.uart_spool_v1 import oracle


def decode(w):
    def unpack(signal):
        bits=[]
        data=iter(signal.get('data',[]))
        for sym in signal['wave']:
            if sym=='4':
                if 'data' in signal:
                    require(next(data)=='','Unexpected initial data')
                bits.append(None)
            elif sym=='.':
                bits.append(bits[-1])
            elif sym=='=':
                bits.append(int(next(data),2))
            else:
                require(sym in '01','Not a binary waveform')
                bits.append(int(sym))
        require(len(bits)==q.DEPTH+1 and None not in bits[1:],'Incomplete schedule')
        return bits[1:]
    keys={'reset','push','flush','clear_loss','byte_in','mismatch'}
    signals={s['name']:unpack(s) for s in w['signal'] if s['name'] in keys}
    require(set(signals)==keys and any(signals['mismatch']),'Empty mismatch')
    return [(int(i>0 and not signals['reset'][i]),*(signals[k][i]
             for k in ('push','flush','clear_loss','byte_in'))) for i in range(q.DEPTH)]


def project(row):
    """Keep only the actual symbolic input cycles, not implementation state or waveform notation."""
    from .intervention import api
    reduced=dict(row)
    w=reduced.pop('witness')
    return dict(reduced,witness_digest=api.digest(w) if w else None,
                sequence=[list(x) for x in decode(w)] if w else None)


def inputs():
    root=ROOT/'spool'
    records={r['trial']:r for r in review(root)}
    for c in q.TASKS:
        for fault in (None,'flush','priority','policy'):
            yield c,fault or 'reference',q.source(c,fault,shift=c.depth==3),fault is None
    for c in q.TASKS:
        for key,r in records.items():
            if c.key==r['task']:
                yield c,key,json.loads((root/(key+'.json')).read_text())['submission'],r['reward']==1


def verify(proofs,prefix=None,execute=False):
    rows=list(inputs())
    require(len(proofs)==len(rows)==16,'Unexpected cohort')
    for (c,key,text,positive),r in zip(rows,proofs):
        require(c.key==r['task'] and key==r['case'] and fingerprint(text)==r['source']
                and fingerprint(q.wrapper(c))==r['wrapper'] and r['depth']==q.DEPTH and r['reached']
                and r['status']==('bounded_pass' if positive else 'counterexample'),
                'Unbound prefix or discrepancy to review')
        if positive:
            require(r['sequence'] is None and r['witness_digest'] is None,'Unexpected trace')
            continue
        schedule=r['sequence']
        require(isinstance(schedule,list) and len(schedule)==q.DEPTH and schedule[0][0]==0 and
                all(len(x)==5 and all(type(v) is int and v in (0,1) for v in x[:4])
                    and type(x[4]) is int and 0<=x[4]<256 for x in schedule),'Bad schedule')
        if execute:
            # The continuation supplies the normal coverage obligations. The
            # counterexample must be visible before the continuation starts.
            vectors=itertools.chain(schedule,oracle.schedule(c,17))
            tb,v,n=bench(oracle.model(c,vectors),oracle.WIDTHS,oracle.MONITOR)
            outcome=simulate(prefix,(tb+c.sender,v,n),text)
            require(outcome['status']=='counterexample' and outcome['index']<q.DEPTH,
                    'Symbolic discrepancy not reproduced on wire bench')
            yield dict(case=key,task=c.key,source=r['source'],**outcome)
        else:
            yield (key,c.key,r['source'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prefix',type=Path)
    args=p.parse_args()
    proofs=list(map(json.loads,(ROOT/'queue-prefix.jsonl').read_text().splitlines()))
    for r in verify(proofs,args.prefix,True):
        print(json.dumps(r),flush=True)

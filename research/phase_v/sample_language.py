"""Enumerate minimal production programs and quantify redundant observations."""
from argparse import ArgumentParser
from collections import Counter
from functools import lru_cache
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze, require
from task_families.sample_history.fixture import design, bench, simulate
from .screen_gate import counts


def programs(job):
    """Independent suffix search tracking first-separation partitions."""
    d,goal = job.device,job.goal
    depth = job.limit

    @lru_cache(maxsize=None)
    def suffix(states,partition,left):
        if goal=='screen' and partition[0]!=partition[1]:
            return ()
        if not left:
            ok = len(set(partition))==4 if goal=='diagnose' else partition[0] not in partition[2:]
            return ((),) if ok else ()
        result = []
        for i,row in enumerate(design.WORDS[d]):
            nxt, outs = zip(*(design.fault(d,k,s,row) for k,s in enumerate(states)))
            history = list(zip(partition, design.observe(d,goal,outs),strict=True))
            updated = tuple(history.index(x) for x in history)
            result.extend((i,*p) for p in suffix(nxt,updated,left-1))
        return tuple(result)

    try:
        words = suffix((None,)*4,(0,)*4,depth)
    finally:
        suffix.cache_clear()
    require(len(words)==len(set(words))==design.shortest(d,goal)[1] and
            counts(d,goal,depth)==[0]*(depth-1)+[len(words)],'Minimum language mismatch')
    return words


def inventory(job, words):
    labels, waveforms = Counter(), Counter()
    for w in words:
        edges = tuple(design.observe(job.device,job.goal,x) for x in design.run(job.device,w))
        target = tuple(design.differences(job.device,job.goal,w))
        require(len(w)==job.limit and design.accept(job.goal,target),'Not a solution')
        labels[target]+=1
        waveforms[edges]+=1
    return dict(task=job.name, length=job.limit, words=len(words), language=fingerprint(repr(words)),
                fixed_length_space=len(design.WORDS[job.device])**job.limit,
                signatures=len(labels), most_frequent_signature=max(labels.values()),
                traces=len(waveforms), most_frequent_trace=max(waveforms.values()))


def batches(job, words):
    for start in range(0,len(words),2048):
        material,rtl = bench(job, words[start:start+2048])
        yield dict(task=job.name, start=start, rows=material[2], bench=fingerprint(material[0]),
                   vectors=fingerprint(material[1]), source=fingerprint(rtl)),material,rtl


def run(prefix):
    for job in design.objects():
        words = programs(job)
        row = inventory(job,words)
        receipts = []
        for info,material,rtl in batches(job,words):
            result = simulate(material,rtl,prefix)
            require(info['rows']==result['observations'],'Partial trace')
            receipts.append(info)
        require(sum(x['rows'] for x in receipts)==len(words)*(1+job.limit),'Lost words')
        yield dict(row,receipts=receipts)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    print(freeze(args.out,run(args.prefix)))

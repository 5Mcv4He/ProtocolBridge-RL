"""Measure diagnostic exposure without treating checker syntax or bit zero as understanding."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import re

from research.phase_iv6.coverage import freeze,require
from . import escape_entry,policy_audit,semantics as sem

design = escape_entry.design


def syntax(text):
    value = design.study.sim.ports.strip_comments(text)
    return re.findall(r"\w+|[^\s\w]",value)


def shape(text):
    return sem.key([t if not re.match(r"\w",t) or t in ('if','else','case','always','assign',
                    'always_ff','always_comb','begin','end','posedge') else '_' for t in syntax(text)])


def exposure(job,encode):
    src = job.codes[job.side]
    meta = escape_entry.identity(job)
    label = design.compact(job.answer())
    data = policy_audit.messages(job.spec(),meta['file'],job.source(),label)
    target = job.answer()['pin']
    size = next(w for w,k in job.device.outputs if 'got_'+k==target)
    return dict(**sem.identify(dict(problem=meta['problem']),data,encode),parent=job.parents[job.side]['source'],
                arm=meta['arm'],group=job.group(),family=job.family,trace=sem.key(job.base),
                shape=shape(src),initial=meta['initial'],width=size,bit=job.answer()['bit'])


def predict(job,peers):
    # Diagnostic baselines know the requested side. Never run or interpret HDL.
    fields = ['got_'+k for w,k in job.device.outputs]
    count = Counter(syntax(job.codes[job.side]))
    modal = max(fields,key=lambda k:count[k])
    guesses = dict(frequency=dict(pin=modal,cycle=1,bit=0))
    for key,pool in [('side',[x for x in peers if x.side==job.side]),
                     ('layout_side',[x for x in peers if x.side==job.side and x.device.outputs==job.device.outputs]),
                     ('family',[x for x in peers if x.family==job.family])]:
        if pool:
            labels = Counter(design.compact(x.answer()) for x in pool)
            label = min(labels,key=lambda k:(-labels[k],k))
            guesses[key] = next(x.answer() for x in pool if design.compact(x.answer())==label)
    return {name:dict(correct=answer==job.answer(),pin=answer['pin']==job.answer()['pin'])
            for name,answer in guesses.items()}


def analyze(encode):
    panel = list(design.objects())
    rows = []
    for job in panel:
        pool = [x for x in panel if job.group()!=x.group()]
        rows.append(dict(exposure(job,encode),predictions=predict(job,pool)))
    require(len(rows)==len({r['problem'] for r in rows})==66,'Duplicated diagnostic')
    rates = {}
    for method in sorted({k for r in rows for k in r['predictions']}):
        selected = [r['predictions'][method] for r in rows if method in r['predictions']]
        both = [r['predictions'][method]['correct'] and s['predictions'][method]['correct']
                for r,s in zip(rows[::2],rows[1::2],strict=True)
                if all(method in x['predictions'] for x in (r,s))]
        rates[method] = dict(n=len(selected),pin=sum(x['pin'] for x in selected),
                             solved=sum(x['correct'] for x in selected),pairs=len(both),both=sum(both))
    unique = {k:len({r[k] for r in rows}) for k in ('input','initial','prompt','label','text_label',
                                                     'parent','group','family','trace','shape')}
    tokens = {str(n):sum(r['length']<=n for r in rows) for n in (1024,2048,4096,8192)}
    return rows,dict(vocabulary=sem.VOCAB,template=sem.TEMPLATE,unique=unique,within=tokens,rates=rates,
                     label_tokens=sum(r['answer'] for r in rows),tokens=sum(r['length'] for r in rows),
                     scalar=sum(r['width']==1 for r in rows),
                     zero=sum(r['bit']==0 for r in rows),max_length=max(r['length'] for r in rows))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('tokenizer',type=Path)
    cli.add_argument('out',type=Path)
    args = cli.parse_args()
    table,stats = analyze(sem.chatml(args.tokenizer))
    args.out.mkdir(parents=True)
    pin = freeze(args.out/'features.jsonl',table)
    print(freeze(args.out/'baselines.jsonl',[dict(stats,features=pin)]))

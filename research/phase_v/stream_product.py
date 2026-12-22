"""Reconstruct operator-only, solved engineering controls. Never treat them as model runs."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze,require
from . import semantics as s,stream_gate as fixture,ownership as rtl
from .policy_audit import messages


def tasks():
    for engine,file in [(rtl,'target.sv'),(fixture,'stimulus.json')]:
        for p in engine.design.objects():
            for k in engine.design.STARTS:
                job = ('isolation' if engine is fixture else 'scoreboard' if p.observer else 'device')
                contract = p.name if engine is fixture else p.family+'-'+p.mode
                parents = [d.family+'-'+d.mode for d in p.profiles] if engine is fixture else []
                base = s.identity(p.spec(),file,p.source(k),p.family,'stream-ownership-1',contract,job,parents)
                yield dict(base,start=k,task=p.name,joint='stream-ownership-1'),p,engine


def controls(p,engine):
    if engine is fixture:
        for name,seq,labels,reward in fixture.controls(p):
            if reward==1:
                yield name,json.dumps([seq,labels],separators=(',',':'))+'\n'
    else:
        for name in rtl.design.LEGAL:
            yield name,p.source(name)


def examples(encode,prefix):
    problems = list(tasks())
    require(len({r['problem'] for r,_,_ in problems})==len(problems),'Duplicated input')
    result = []
    with TemporaryDirectory() as td:
        for meta,p,engine in problems:
            file = meta['file']
            path = Path(td)/file
            evaluator = engine.Grade(p,prefix)
            for name,answer in controls(p,engine):
                chat = messages(p.spec(),file,p.source(meta['start']),answer)
                path.write_bytes(chat[-1]['content'].encode())
                grade = evaluator.evaluate(path,'terminal')
                require(grade['reward']==1,'Control not verified')
                row = s.identify(meta,chat,encode)
                # Trace hashes are conditioned on a particular stimulus, not universal functions.
                trace = (grade['vectors'] if engine is rtl else s.key(json.loads(answer)[1]))
                result.append(dict(row,kind='engineering_control',partition='diagnostic',
                                   variant=name,artifact=grade['source_sha256'],messages=chat,
                                   behavior=trace,verifier=s.key(grade['verifier'])))
    s.isolate(result,strict=True)
    return result


def stats(rows):
    keys = ('source','task','template','contract','initial','problem','normalized','prompt',
            'target','artifact','text_label','label','behavior')
    count = Counter(r['label'] for r in rows)
    unique = {r['label']:r['answer'] for r in rows}
    return dict(rows=len(rows),distinct={k:len({r[k] for r in rows}) for k in keys},
                joint_groups=len(s.groups(rows,('joint','template','source','initial','label','problem'))),
                repeated_label_groups=sum(n>1 for n in count.values()),
                total_tokens=sum(r['length'] for r in rows),
                target_tokens=sum(r['answer'] for r in rows),unique_target_tokens=sum(unique.values()),
                min_length=min(r['length'] for r in rows),max_length=max(r['length'] for r in rows),
                at_most_1024=sum(r['length']<=1024 for r in rows))


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    for name in ('codec','dest'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    from .stream_entry import STREAMS,PROBES
    STREAMS.audit()
    PROBES.audit()
    data = examples(s.chatml(args.codec),args.prefix)
    from .exposure import authorize
    authorize(data,'stream-ownership-1')
    print(stats(data))
    print(freeze(args.dest,data))

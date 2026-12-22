"""Operator-only diagnostic of feedback with privileged pairs, never a model baseline."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from research.phase_iv6.coverage import freeze,require
from . import diagnostic as lab,stream_product
from .channels import v


def control(entry):
    bank,_,_,p = entry
    if bank is lab.production_entry.PROGRAM:
        gate = lab.production_entry.programs
        return gate.design.encode(gate.answers(p)[0])
    if bank is lab.production_entry.RETEST:
        return min(lab.production_entry.retest.labels(p))
    if bank is lab.stream_entry.STREAMS or bank is lab.stream_entry.PROBES:
        return next(stream_product.controls(p,bank.engine))[1]
    if bank is lab.alarm_entry.ALARM:
        return p.reference(p.bank.engine.design.LEGAL[0],p.level)
    if bank is lab.conflict_entry.RULES:
        return p.source('good')
    _,base,device,_,_ = p[-1]
    return device.source(base.engine.design.LEGAL[0])


def scripted(step,actions):
    calls = [dict(type='function',id=f'control-{step}-{k}',
                  function=dict(name=n,arguments=json.dumps(args))) for k,(n,args) in enumerate(actions)]
    msg = dict(role='assistant',content=None,tool_calls=calls)
    # Schema fixtures only. These counts are never service usage.
    return dict(model='offline-control',id=f'scripted-control-{step}',
                choices=[dict(message=msg,finish_reason='tool_calls')],
                usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))


def probe(entry,answers,root,prefix):
    name = entry[1]['file']
    seen,queries = [],[]
    choice = []
    def send(step,body,timeout):
        if step==1:
            queries.append(v.api.digest(body))
            return scripted(step,[('read',dict(file='spec.md')),('read',dict(file=name)),('test',{})])
        result = json.loads(body['messages'][-1]['content'])
        seen.append([result['status'],result.get('category')])
        if step<=len(answers)+1:
            return scripted(step,[('edit',dict(file=name,content=answers[step-2])),('test',{})])
        index = next((k for k,(status,_) in enumerate(seen[1:]) if status=='PASS'),0)
        choice.append(index)
        edit = [('edit',dict(file=name,content=answers[index]))] if index!=len(answers)-1 else []
        return scripted(step,edit+[('submit',{})])

    result = lab._run(entry,root,send,prefix)
    require(result['submitted'] and result['tests']==len(answers)+1 and len(choice)==len(queries)==1
            and result['server_models']==['offline-control'],'Script protocol mismatch')
    return dict(config=entry[1]['config'],prompt=queries[0],feedback=seen,selected=choice[0],
                reward=result['reward'],heldout=result['heldout'])


def assignments(entries):
    from itertools import combinations
    groups = defaultdict(list)
    for entry in entries.values():
        bank,item,slot,p = entry
        if bank is not lab.production_entry.RETEST:
            groups[bank.stem,item['family'],slot['initial']].append(entry)
    for group in groups.values():
        if len(group) in (2,3):
            yield from combinations(group,2)
        else:
            for e in group:
                yield (e,)
    logs = {e[3].name:e for e in entries.values() if e[0] is lab.production_entry.RETEST}
    for a,b in lab.production_entry.retest.groups():
        yield logs[a.name],logs[b.name]


def pin(text):
    from hashlib import sha256
    return sha256(text.encode()).hexdigest()


def contrast(group,prefix):
    require(len(set(e[2]['initial'] for e in group))==1 and
            len(set(e[2]['spec'] for e in group))==len(group),'Non-matched rules')
    targets = [control(e) for e in group]
    answers = sorted(set(targets),key=pin)
    legs = []
    for e,own in zip(group,targets,strict=True):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            r = probe(e,answers,work/'run',prefix)
            selected = r['selected']
            require(lab.digest(work/'run/session/submission'/e[1]['file'])==pin(answers[selected]),
                    'Selection drift')
            scores = []
            for k,text in enumerate(answers):
                if k==selected:
                    scores.append([r['reward'],r['heldout']])
                else:
                    src = work/e[1]['file']
                    src.write_bytes(text.encode())
                    result = lab.grade_file(e,src,prefix)
                    scores.append([result[x]['reward'] for x in ('terminal','heldout')])
            require(scores[answers.index(own)]==[1,1],'Control rejection')
            legs.append(dict(r,own=answers.index(own),scores=scores))
    require(len({r['prompt'] for r in legs})==1,'First message leaks condition')
    return dict(panel=group[0][0].stem,answers=list(map(pin,answers)),legs=legs)


def measure(prefix,entries):
    for group in assignments(entries):
        yield contrast(group,prefix)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    freeze(args.output,measure(args.prefix,lab.register(short=False)))

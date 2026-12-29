"""Generate open tasks, recover baseline outputs and replay answers without weights."""
import argparse
import json
from pathlib import Path

from research.phase_vi.assets import pin, require
from research.phase_vi.pipeline import read
from research.phase_vii.archive import load
from . import field, receipts, stats, study, verify, recycle


def messages(key):
    # Keep object, damage mask, version and trial metadata out of the prompt.
    info = study.ALL[key]
    system = ('Return exactly one complete Verilog module. No prose or Markdown.'
              if info.mode == 'full' else
              'Return the requested hardware assignment only. No prose or Markdown.')
    for item in study.material(key)[1]['test']:
        yield dict(id=pin('v1/'+item['prompt']),
                   messages=[dict(role='system', content=system),dict(role='user',content=item['prompt'])])


def recover(key, arm):
    options = study.ALL[key].arms
    require(arm in options, 'Not a baseline for that block')
    job = list(load(key, receipts.OUT))[options.index(arm)]
    require(job['run'] == key+'-'+arm, 'Unexpected job')
    rows = []
    for t, item, a in zip(study.material(key)[1]['test'], messages(key), job['result']['rows'], strict=True):
        require(a['id']==t['id'], 'Wrong order')
        rows.append(dict(id=item['id'], text=a['text']))
    return rows


def score(key, answers):
    info = study.ALL[key]
    domain = study.material(key)[1]['test']
    require(isinstance(answers, list) and len(answers)==len(domain), 'Expected one answer per task')
    raw = []
    for question, target, answer in zip(messages(key),domain,answers,strict=True):
        require(question['id']==answer['id'] and isinstance(answer['text'],str),
                'Reordered, mixed or non-text answers')
        raw.append(dict(id=target['id'],text=answer['text']))
    if info.panel=='field':
        evidence = field.grade(raw)
        metrics = field.summarize([dict(grade=evidence)])
    else:
        evidence = verify.grade(info.panel,info.mode,raw)
        metrics = stats.inventory(evidence['rows'])
    return dict(study=key,summary=metrics,rows=[dict(row,id=a['id']) for row,a in
                zip(evidence['rows'],answers,strict=True)])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('block',choices=['catalog','diagnose',*study.ALL])
    flags=p.add_mutually_exclusive_group()
    flags.add_argument('--train',help='Export only the specified training arm')
    flags.add_argument('--recover',help='Return ordered {id,text} from a released run')
    flags.add_argument('--score',type=Path,help='Evaluate a trusted JSON array of {id,text}')
    args=p.parse_args()
    k=args.block
    if k in ('catalog','diagnose') and any((args.train,args.recover,args.score)):
        p.error('Choose an experiment block')
    if k=='catalog':
        output = [dict(key=s, **vars(v), trials_per_arm=len(study.material(s)[1]['test']))
                  for s,v in study.ALL.items()]
    elif k=='diagnose':
        output = [dict(id=item['id'],**item['public'])
                  for item in recycle.questions(read(receipts.OUT/'recycle.json'))]
    elif args.train:
        train=study.material(k)[0]
        require(k==study.ALL[k].train and args.train in train,'Only training blocks contain fits')
        output=[dict(prompt=r['prompt'],answer=r['answer']) for r in train[args.train]]
    elif args.recover:
        output = recover(k,args.recover)
    elif args.score:
        output = score(k,read(args.score))
    else:
        output = list(messages(k))
    print(json.dumps(output,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()

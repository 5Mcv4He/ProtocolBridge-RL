"""Exhaustive behavior audit of observed controller submissions. No evaluation labels exported."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_iv6.coverage import require,read,freeze
from research.phase_ii.audit import fingerprint
from . import observations,portable,semantics as sem
from .pulse_entry import PULSE


def audited(index,pin,encode,prefix):
    history,_ = observations.collect(PULSE,3,index.parent,index,pin,set(),{})
    tasks = {i['config']:(s,p) for i,s,p in PULSE.catalog()}
    values = {x['problem']:x for x in portable.build(encode)}
    seen = Counter()
    docs = {}
    for ref in read(index):
        for d in read(index.parent/ref['batch']/'records.jsonl'):
            t = d['slot']['trial']
            require(t not in docs,'Repeated run')
            docs[t] = d
    with TemporaryDirectory() as tmp:
        candidate = Path(tmp)/portable.FILE
        for row in history:
            t = row['trial']
            doc = docs.pop(t)
            slot,p = tasks[row['config']]
            problem = portable.problem(p,slot['origin'],slot['arm'])
            q = values[problem['problem']]
            require(q['partition']!='evaluation' and slot['arm']==q['relation'],'Out-of-scope input')
            seen[q['problem']] += 1
            item = dict(trial=t,config=row['config'],problem=q['problem'],input=q['input'],prompt=q['prompt'],
                        normalized=q['normalized'],
                        initial=q['initial'],contract=q['contract'],level=p.level,source=q['source'],
                        template=q['template'],relation=q['relation'],partition=q['partition'],
                        submitted=row['submitted'],reward=row['reward'],repair=row['repair'],
                        tokens=row['tokens'],category=row['category'])
            if row['submitted']:
                text = doc['submission']
                candidate.write_bytes(text.encode())
                result = portable.grade(q['problem'],candidate,prefix)
                require(result['source']==row['source'] and result['reward']==row['reward']
                        and result['category']==row['category'],'Fresh terminal differs')
                draft = doc['initial'][portable.FILE]
                chat = portable.messages(p.spec(),portable.FILE,draft,text)
                info = sem.identify(problem,chat,encode)
                require(info['input']==q['input'] and info['prompt']==q['prompt'],'Input mismatch')
                item.update(file=fingerprint(text),label=info['label'],
                            target=info['target'],text_label=info['text_label'],length=info['length'],
                            label_repeat=info['label']==q['label'])
                if result['reward'] is not None:
                    stats = portable.compare(p,draft,text)
                    require((stats['behavior']==q['behavior'])==(not stats['errors'])==
                            (row['reward']==1),'Unexpected function')
                    item.update(behavior=stats['behavior'],original_errors=len(stats['before']),
                                remaining=len(stats['errors']),fixed=len(stats['fixed']),
                                regressed=len(stats['regressed']),size=stats['total'])
                    if q['partition']=='train' and row['reward']==1:
                        candidate.write_bytes(chat[-1]['content'].encode())
                        result = portable.grade(q['problem'],candidate,prefix,diagnostic=True)
                        require(result['reward']==1 and result['diagnosis']==stats,'Formatted target drift')
                        item['verified_target'] = True
                        item['messages'] = chat
            yield item
    require(not docs and len(seen)==len(tasks) and set(seen.values())=={3},'Incomplete sampling')


def report(rows):
    binary = [r for r in rows if r['reward'] is not None]
    success = [r for r in binary if r['reward']==1]
    def diversity(group):
        return {k:len({r[k] for r in group if k in r}) for k in
                ('input','contract','initial','source','template','file','label','behavior')}
    return dict(n=len(rows),submitted=sum(r['submitted'] for r in rows),success=len(success),
                failed=len(binary)-len(success),null=len(rows)-len(binary),
                fixed_and_broke=sum(bool(r['regressed'] and r['fixed']) for r in binary),
                repairs=sum(r['repair'] for r in rows),tokens=sum(r['tokens'] for r in rows),
                same_label_as_control=sum(r['label_repeat'] for r in success),
                all_distinct=diversity(rows),correct_distinct=diversity(success))


def build(index,pin,tokenizer,prefix,out):
    codec = sem.chatml(tokenizer)
    rows = list(audited(index,pin,codec,prefix))
    chosen = []
    # Treat diagnostic overlaps as exposure. Never export diagnostic or independent answers.
    keys = ('problem','input','initial','prompt','normalized','label','target','text_label','behavior')
    anchors = portable.build(codec)
    # Blank submissions have no answer identity. Avoid joining them by a common sentinel.
    linked = [dict(r,**{k:('absent',r['trial']) for k in keys if k not in r}) for r in rows]
    for group in sem.groups(anchors+linked,keys):
        if any(r['partition']!='train' for r in group):
            continue
        options = [r for r in group if r.get('verified_target')]
        if options:
            chosen.append(min(options,key=lambda r:(r['length'],r['trial'])))
    out.mkdir(parents=True)
    picks = freeze(out/'review.jsonl',chosen)
    for row in rows:
        row.pop('messages',None)
    detail = freeze(out/'observations.jsonl',rows)
    axes = {k:{x:report([r for r in rows if r[k]==x]) for x in sorted({r[k] for r in rows})}
            for k in ('level','relation','source','partition')}
    return freeze(out/'summary.jsonl',[dict(index=pin,tokenizer=sem.VOCAB,template=sem.TEMPLATE,
                   overall=report(rows),by=axes,detail=detail,review=picks,candidates=len(chosen))])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    for name in ('index','tokenizer','out'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    parser.add_argument('--sha256',required=True)
    args = parser.parse_args()
    print(build(args.index,args.sha256,args.tokenizer,args.prefix,args.out))

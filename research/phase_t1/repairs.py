"""Local-only trace-to-patch experiment, three complete serial control assignments."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import re
import tempfile

from transformers import AutoTokenizer
from research.phase_t0.audit import load,digest,file_digest,dump
from research.phase_t0.data import write_rows,validate_input_split
from task_families.stereo_ingress import contract as ct,check
from task_families.lin_service import logic
from .fit import encode_row,read
from .history import norm,fingerprint

PORTS={p.name:p for p in ct.ports()}


def compact(c):
    channel='prev_ws' if c.lag else 'ws'
    permit={'drop':'never','replace':'always','guard':'only if protect=0'}[c.retention]
    winner='clear' if c.clear_wins else 'loss'
    return f"""Serial audio receiver. Pre-edge independent bits {' '.join(ct.INPUTS)} except first_bit and last_bit never coincide.
Synchronous rst forces all outputs low above every rule.
next_right samples select_right on first_bit, else holds saved_right.
Selected arrival requires live, last_bit and {channel} matching saved_right.
No room when full without take. write_word on selected arrival with room. On selected arrival without room write {permit}.
Loss on any selected arrival without room, even overwrite. next_pending holds pending until clear, sets on loss; {winner} wins a tie.
Return three assign statements only, one per output. Use only input names, 1'b0, 1'b1, parentheses, unary ~ and binary & ^ |. No XNOR, adjacent ~~ or comments. Max 160 lexical tokens and 2048 ASCII bytes."""


def example(c,src,record):
    assert record['outputs_msb_first']==ct.OUTPUTS
    vals=record['inputs']
    pins=tuple(vals[k]for k in ct.INPUTS)
    assert not (pins[1] and pins[2]) and set(pins)<={0,1}
    actual=check.bits(logic.evaluate(t,vals) for t in check.parse(src.encode()))
    goal=check.bits(check.isolated(c,pins))
    assert goal==record['expected'] and actual==record['actual'] and actual!=goal
    return ('\nPublic failure in listed input and output order: inputs '+check.bits(pins)+
            ', got '+actual+', expected '+goal+'.')


def public(c,src):
    trees=check.parse(src.encode())
    for seq in check.table(c,'public'):
        for pins,_,goal,_ in seq:
            vals=dict(zip(ct.INPUTS,pins,strict=True))
            actual=tuple(logic.evaluate(t,vals) for t in trees)
            if goal!=actual:
                return example(c,src,dict(outputs_msb_first=ct.OUTPUTS,inputs=vals,
                                         actual=check.bits(actual),expected=check.bits(goal)))
    raise ValueError('Not a failing program')


@lru_cache(None)
def replay(c,src,prefix,role):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'policy.sv'
        path.write_text(src)
        return check.Grader(c,prefix).evaluate(path,role)['reward']


def make(c,src,answer,hint,mode,key,level):
    prompt=compact(c)
    if mode=='design':
        src=''
    else:
        prompt+='\nRepair this program:\n'+src.strip()
        if mode=='feedback':
            prompt+=hint
    if mode=='reference':
        answer=ct.program(c,'reference')
    return dict(id=key+'-'+mode,contract=c.name,level=level,object='stereo',form=mode,
                initial=src,prompt=prompt,answer=answer.strip())


def collect(assets,out):
    prefix=assets/'icarus'
    d=assets/'data/pilot-v4'
    validate_input_split(d)
    assert read(d/'manifest.json')['files']==read(Path('experiments/phase-t0/summary.json'))['dataset']['sha256']
    out.mkdir(exist_ok=False)
    tok=AutoTokenizer.from_pretrained(assets/'models/qwen-coder-15-q4',local_files_only=True)
    exclusion={norm(r['initial']) for k in ['train','valid','evaluation'] for r in load(d/(k+'.jsonl'))}
    train={k:[] for k in ('design','repair','feedback','reference')}
    seen=set()
    old=[]
    counts=Counter()
    for r in load(d/'train.jsonl'):
        c=PORTS[r['task']]
        assert c.spec()==r['spec']
        src=r['initial']
        for j,z in enumerate(r['public_trace']):
            a,o=z['action'],z['observation']
            if a['tool']=='edit' and o['status']=='EDITED':
                src=a['content']
            if a['tool']!='test' or o['status']!='FAIL':
                continue
            counts['fail']+=1
            assert digest(src)==o['source_sha256']
            exclusion.add(norm(src))
            if not o.get('public_sample'):
                counts['no_sample']+=1
                continue
            hint=example(c,src,o['public_sample'])
            key=(c.name,norm(src))
            if key in seen:
                counts['duplicate']+=1
                continue
            seen.add(key)
            for role in ['terminal','heldout']:
                for text,truth in [(src,0),(r['answer'],1),(ct.program(c,'reference'),1)]:
                    assert replay(c,text,prefix,role)==truth
            ident=fingerprint([r['trial'],j])
            for k,g in train.items():
                g.append(make(c,src,r['answer'],hint,k,ident,'train'))
            old.append(dict(key=ident,parent=r['trial'],task=c.name,source=digest(src),
                            target=digest(r['answer']),at=j,role='public'))
            counts['keep']+=1
    write_rows(out/'lineage.jsonl',old)
    known={x['contract'] for x in train['repair']}
    assert len(known)==8
    valid,dev=[],[]
    # All challenge edits are new, distinct from T0 initial programs and historic failures.
    for name,c in PORTS.items():
        target=ct.program(c,'alternative')
        assert replay(c,target,prefix,'terminal')==1
        base=ct.program(c,'reference')
        initial=[]
        for pin in ['live','saved_right','rst','pending','select_right','last_bit','take','full']:
            for match in re.finditer(r'\b'+pin+r'\b',base):
                src=base[:match.start()]+'(~'+pin+')'+base[match.end():]
                if norm(src) in exclusion:
                    continue
                try:
                    hint=public(c,src)
                except (logic.Invalid,ValueError):
                    continue
                assert replay(c,src,prefix,'terminal')==0
                initial.append((src,hint))
                exclusion.add(norm(src))
                break
        assert len(initial)>=4,(name,len(initial))
        for i,(src,hint) in enumerate(initial[:4]):
            level='seen' if name in known else 'combination'
            for form in (['repair'] if i==0 else ['repair','feedback']):
                (valid if i==0 else dev).append(make(c,src,target,hint,form,f'{name}-{i}',level))
    files={}
    stats={}
    def features(x):
        t,b=encode_row(tok,x)
        assert len(t)<=1024
        return (fingerprint(t[:b]),fingerprint(t[b:]),norm(x['initial']),b,len(t)-b)
    for name,group in dict(train,valid=valid,dev=dev).items():
        files[name]=write_rows(out/(name+'.jsonl'),group)
        keys=list(map(features,group))
        stats[name]=dict(n=len(group),prompts=len({k[0]for k in keys}),labels=len({k[1]for k in keys}),
                         prompt_tokens=sum(k[3] for k in keys),answers=sum(k[4] for k in keys))
        if name in train:
            right=list(map(features,dev+valid))
            for col in (0,2):
                assert not {x[col] for x in keys}&{x[col] for x in right}
            stats[name]['eval_label_hits']=sum(x[1] in {k[1] for k in keys}for x in right)
    dump(out/'manifest.json',dict(train_source=file_digest(d/'train.jsonl'),files=files,
         checker=check.identity(),counts=dict(counts),stats=stats,source=file_digest(Path(__file__))))
    print(counts,stats)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('assets',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    collect(a.assets,a.out)

"""Control the number of distinct error inputs while varying behavioral width."""
import argparse
from collections import Counter
from pathlib import Path
from transformers import AutoTokenizer
from research.phase_t0.audit import load,file_digest,dump
from research.phase_t0.data import write_rows
from .build import starts,sample
from .verify import grade,emulate
from .fit import read
from .freeze import keys,conflicts
from .plan import Plan


def design(storage,assets):
    root=storage/'data'
    out=root/'coverage-v1'
    out.mkdir()
    tok=AutoTokenizer.from_pretrained(assets/'models/qwen-coder-15-q4',local_files_only=True)
    held=[x for f in sorted(root.glob('*/*.jsonl')) if f.stem in ('dev','valid','final')
          and f.parent.name!='history-v1' for x in load(f)]
    history=[dict(keys(tok,x),level=x['level'])for x in held]
    reserved={(x['object'],emulate(x['object'],x['initial']))for x in held if x['initial']}
    original=list(load(root/'strategies-v1/mid48.jsonl'))
    alternate={x['contract']:x['answer']for x in load(root/'strategies-v1/mixed.jsonl')}
    new=original.copy()
    other=original.copy()
    for i in range(0,len(original),4):
        old=original[i:i+4]
        name=old[0]['object']
        index=old[0]['index']
        occupied={emulate(name,x['initial']) for x in old}
        assert len(occupied)==2
        for j in (1,3):
            x=old[j]
            target=grade(x,x['initial'])['errors']
            candidates=[]
            for slot,(text,n) in enumerate(starts(name,index)):
                behavior=emulate(name,text)
                if (name,behavior) in reserved or behavior in occupied:
                    continue
                distance=abs(target-grade(x,text)['errors'])
                candidates.append((abs(n-x['defects']),distance,slot))
            slot=min(candidates)[2]
            new[i+j]=sample(name,index,slot,'extra')
            occupied.add(emulate(name,new[i+j]['initial']))
            other[i+j]=dict(x,answer=alternate[x['contract']])
        assert len(occupied)==4
    assert [x['answer'] for x in new]==[x['answer']for x in original]
    assert [x['prompt'] for x in other]==[x['prompt']for x in original]
    assert len({x['prompt']for x in new})==192
    report={}
    for name,items in [('mid48',original),('fourbugs',new),('twoforms',other)]:
        rep=[keys(tok,x)for x in items]
        results=conflicts(rep,history)
        for k in ('label','normalized_label','text','prompt','input_tokens','normalized','initial','initial_behavior'):
            assert not results[k],(name,k,results[k])
        errors=[]
        for x in items:
            assert grade(x,x['answer'],assets/'icarus')['reward']==1
            v=grade(x,x['initial'],assets/'icarus')
            assert v['reward']==0
            errors.append(v['errors']/v['total'])
        stamp=write_rows(out/(name+'.jsonl'),items)
        report[name]=dict(file=stamp,prompts=len({x['prompt']for x in items}),
          labels=len({x['answer']for x in items}),faults=Counter(x['defects']for x in items),
          distance=sum(errors)/len(items),overlaps=results)
        print(name,{k:v for k,v in report[name].items() if k not in ('file','overlaps')})
    dump(out/'manifest.json',report)
    plan=Plan(storage,assets,'D2: exact contract schedule, double distinct faults or expression variants')
    plan.pin(out/'manifest.json')
    for seed in (21,22,23):
        for arm in ('fourbugs','twoforms'):
            plan.train(f'{arm}-15-{seed}','15',out/(arm+'.jsonl'),96,seed=seed,middle=False)
    plan.save(storage/'plans/coverage.json')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('storage','assets'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    design(a.storage,a.assets)

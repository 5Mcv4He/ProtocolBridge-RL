"""Measure full examples and visible trajectories with the actual candidate tokenizer."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import numpy as np
from transformers import AutoTokenizer
from .audit import load, dump, digest
from .data import messages

def encode(tokenizer, row):
    prompt=tokenizer.apply_chat_template(messages(row),tokenize=True,add_generation_prompt=True,return_dict=False)
    full=tokenizer.apply_chat_template(messages(row,True),tokenize=True,add_generation_prompt=False,return_dict=False)
    assert full[:len(prompt)]==prompt and len(full)>len(prompt)
    return full,len(prompt)

def stats(values):
    x=np.array(values)
    return dict(n=len(x),total=int(x.sum()),min=int(x.min()),max=int(x.max()),
                quantiles={str(q):float(np.quantile(x,q))for q in (.1,.5,.9,.95,.99)})

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('model',type=Path)
    p.add_argument('audit',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    t=AutoTokenizer.from_pretrained(a.model,local_files_only=True,trust_remote_code=False)
    lengths=[]
    counts=defaultdict(list)
    for r in load(a.audit/'visible.jsonl'):
        if not r['candidate'] or not isinstance(r['answer'],str): continue
        tokens,bound=encode(t,r)
        trajectory=t.encode(json.dumps(r['public_trace'],ensure_ascii=False),add_special_tokens=False)
        row=dict(trial=r['trial'],family=r['family'],input=bound,output=len(tokens)-bound,
                 complete=len(tokens),visible_trajectory=len(trajectory),repair=r['repair'])
        lengths.append(row)
        for k in ('input','output','complete','visible_trajectory'): counts[k].append(row[k])
    result=dict(tokenizer=str(a.model),tokenizer_sha256=digest((a.model/'tokenizer.json').read_bytes()),
                population='2338 outside-reserve positive-review candidates, before T0 admission',
                distributions={k:stats(v)for k,v in counts.items()},
                contexts={str(n):dict(complete=sum(r['complete']<=n for r in lengths),
                                     output_tokens=sum(r['output']for r in lengths if r['complete']<=n),
                                     supervised_fraction=(sum(r['output']for r in lengths if r['complete']<=n)/
                                       max(1,sum(r['complete']for r in lengths if r['complete']<=n))),
                                     whole_visible_trace=sum(r['visible_trajectory']<=n for r in lengths))
                          for n in (512,1024,2048,4096,8192)},
                caveat='visible_trajectory is serialized delivered tool events, not the unavailable full model reasoning/token stream')
    dump(a.out,result)
    with a.out.with_suffix('.jsonl').open('x')as f:
        for r in lengths: f.write(json.dumps(r)+'\n')
    print(json.dumps(result))

if __name__=='__main__': main()

"""Evidence-only grading. None denotes unknown or not applicable, never success."""
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import sys
from .panel import grade,load,save,read,file_digest,emulate,oracle,TRAIN
from .queue import write

def version(text):
    return sha256(text.encode()).hexdigest()

def verdict(x,text,prefix):
    v=grade(x,text,prefix)
    v.pop('seconds',None)
    v.update(version=version(text),scope='finite',interface=v['syntax'])
    return v

def prefer(a,b):
    if a['reward'] is None or b['reward'] is None:return 0,'unknown'
    if a['reward']!=b['reward']:
        w=b if a['reward'] else a
        return (1 if a['reward'] else -1),'strict_regression' if w['new_errors'] else 'strict'
    if a['reward']==1:return 0,'both_pass'
    def dominates(x,y):
        cols=['errors','boundary_errors','new_errors']
        return all(x.get(k) is not None and y.get(k) is not None and x[k]<=y[k] for k in cols) and x['errors']<y['errors']
    if dominates(a,b):return 1,'partial'
    if dominates(b,a):return -1,'partial'
    return 0,'incomparable'

def strict_pairs(items,prefix):
    other={(x['group'],x['side'],x['form']):x for x in items}
    for x in items:
        a=x['answer']
        av=verdict(x,a,prefix)
        assert av['reward']==1
        rival=other[x['group'],1-x['side'],x['form']]['answer']
        for source,b in [('opposite_rule',rival),('unchanged',x['initial'])]:
            bv=verdict(x,b,prefix)
            assert bv['reward']==0 and prefer(av,bv)[0]==1
            yield record(x,a,av,b,bv,source,None)

def record(x,a,av,b,bv,source,policy):
    sign,reason=prefer(av,bv)
    assert sign>0 and a.strip()!=b.strip()
    return dict(task=x,prompt=x['prompt'],chosen=a,rejected=b,positive=av,negative=bv,reason=reason,
                origin=source,same_policy=policy is not None,policy=policy,confidence='full_domain' if reason.startswith('strict') else 'partial_order',
                uncertainty=None if reason.startswith('strict') else 'boundary or regression tradeoff outside measured scope')

def historic(t1,tools):
    from collections import Counter
    from transformers import AutoTokenizer
    from research.phase_t1.fit import system
    raw=load(t1/'data/panel-v1/train.jsonl')
    tok=AutoTokenizer.from_pretrained(tools/'models/qwen-coder-15-q4',local_files_only=True)
    audit=Counter()
    kept=[]
    seen=set()
    for method in ('observe','strict','dense','mean'):
        d=t1/'runs'/('o1-'+method)/'model'
        assert file_digest(d/'groups.jsonl')==read(d/'result.json')['groups_hash']
        for g in load(d/'groups.jsonl'):
            x=raw[g['position']]
            assert x['id']==g['task'] and tok.apply_chat_template(system(x['prompt']),tokenize=True,
                add_generation_prompt=True,return_dict=False)==g['prompt']
            rows=[]
            for y in g['candidates']:
                v=verdict(x,y['output'],tools/'icarus')
                assert v['reward']==y['reward']
                rows.append((y['output'],v))
            for (a,av),(b,bv) in combinations(rows,2):
                sign,reason=prefer(av,bv)
                audit[reason]+=1
                if not sign:continue
                if sign<0:a,av,b,bv=b,bv,a,av
                key=(x['prompt'],a.strip(),b.strip())
                if key not in seen:
                    seen.add(key)
                    kept.append(record(x,a,av,b,bv,'t1-'+method,g['before']))
    return kept,audit

def build(root,t1,tools):
    out=root/'preferences'
    out.mkdir()
    prefix=tools/'icarus'
    pool=list(strict_pairs(load(root/'v2/paired.jsonl'),prefix))
    check=list(strict_pairs([x for x in load(root/'v2/dev.jsonl') if x['form']=='paired'],prefix))
    hist,audit=historic(t1,tools)
    pool+=list(strict_pairs(load(root/'v2/paraphrase.jsonl')[1::2],prefix))
    assert len({(x['prompt'],x['chosen'],x['rejected'])for x in pool})==len(pool)
    assert not {x['prompt']for x in pool+hist}&{x['prompt']for x in check}
    for name,rows in [('train',pool),('valid',check),('historic',hist)]:
        save(out/(name+'.jsonl'),rows)
    meta=dict(counts=[len(pool),len(check),len(hist)],historic_comparisons=audit,
              hashes={x.name:file_digest(x)for x in out.glob('*.jsonl')})
    write(out/'receipt.json',meta)
    print(meta['counts'],audit)

if __name__=='__main__':build(*map(Path,sys.argv[1:]))

"""Post-hoc diagnostic: nontraining parents with a real failure but no logged sample."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
from transformers import AutoTokenizer
from research.phase_t0.audit import digest,dump,load,file_digest
from research.phase_t0.data import write_rows
from research.phase_t0.error_surface import PINS
from task_families.lin_service import logic
from task_families.stereo_ingress import check,contract as ct
from .fit import read,encode_row
from .history import fingerprint
from .plan import Plan
from .repairs import replay,make,public,PORTS
from .overlap import dense


@lru_cache(maxsize=512)
def signature(src):
    trees=check.parse(src.encode())
    def packed(b):
        env=dict(zip(ct.INPUTS,b,strict=True))
        a,u,v=(logic.evaluate(t,env)for t in trees)
        return (a<<2)|(u<<1)|v
    return bytes(map(packed,PINS))


def changed(row):
    c=PORTS[row['contract']]
    faulty=signature(row['initial'])
    good=signature(row['answer'])
    assert faulty!=good
    mask=0
    for x,y in zip(faulty,good,strict=True):
        mask|=x^y
    return mask


def prepare(storage,assets):
    source=assets/'data/pilot-v4/train.jsonl'
    d=storage/'data/history-v1'
    prefix=assets/'icarus'
    assert file_digest(source)==read(d/'manifest.json')['train_source']
    out=storage/'data/history-legacy-v1'
    out.mkdir()
    tok=AutoTokenizer.from_pretrained(assets/'models/qwen-coder-15-q4',local_files_only=True)
    lineage=list(load(d/'lineage.jsonl'))
    parents={x['parent'] for x in lineage}
    known=list(load(d/'repair.jsonl'))
    drafts={dense(x['initial'])for x in known}
    goals={dense(x['answer']) for k in ('reference','repair') for x in load(d/(k+'.jsonl'))}
    functions={signature(x['initial']) for x in known}
    def encoded(x):
        t,b=encode_row(tok,x)
        assert len(t)<=1024
        return tuple(t[:b]),tuple(t[b:])
    prompts,targets=map(set,zip(*(encoded(x) for k in ('design','reference','feedback','repair')
                                      for x in load(d/(k+'.jsonl')))))
    counts=Counter()
    dev=[]
    meta=[]
    attribution={}
    for role in ('repair','dev'):
        attribution[role]=Counter(changed(x) for x in load(d/(role+'.jsonl')) if x['form']=='repair')
    for r in load(source):
        src=r['initial']
        c=PORTS[r['task']]
        for j,z in enumerate(r['public_trace']):
            a,o=z['action'],z['observation']
            if a['tool']=='edit' and o['status']=='EDITED':
                src=a['content']
            if a['tool']!='test' or o['status']!='FAIL' or o.get('public_sample'):
                continue
            assert o['source_sha256']==digest(src) and c.spec()==r['spec']
            counts['raw']+=1
            if r['trial'] in parents:
                counts['parent']+=1
                continue
            if dense(src) in drafts or dense(src) in goals:
                counts['text']+=1
                continue
            sig=signature(src)
            if sig in functions:
                counts['function']+=1
                continue
            if dense(r['answer']) in goals:
                counts['answer']+=1
                continue
            for role in ('terminal','heldout'):
                assert replay(c,src,prefix,role)==0 and replay(c,r['answer'],prefix,role)==1
            hint=public(c,src)
            uid=fingerprint([r['trial'],j])
            pair=[make(c,src,r['answer'],hint,mode,uid,'legacy')for mode in ('repair','feedback')]
            if any(p in prompts or t in targets for p,t in map(encoded,pair)):
                counts['tokens']+=1
                continue
            assert all(not any(y in dense(x['prompt']) for y in goals)for x in pair)
            functions.add(sig)
            drafts.add(dense(src))
            meta.append(dict(key=uid,trial=r['trial'],edit=digest(src),task=c.name))
            dev.extend(pair)
            counts['admitted']+=1
    assert dev
    attribution['legacy']=Counter(changed(x)for x in dev if x['form']=='repair')
    write_rows(out/'lineage.jsonl',meta)
    files=dict(dev=write_rows(out/'dev.jsonl',dev),valid=write_rows(out/'valid.jsonl',load(d/'valid.jsonl')))
    dump(out/'manifest.json',dict(checker=check.identity(),files=files,counts=counts,
         distinct_parents=len({x['trial']for x in meta}),distinct_tasks=len({x['task']for x in meta}),
         changed_outputs=attribution,revision=file_digest(Path(__file__))))
    print(counts,attribution,flush=True)
    plan=Plan(storage,assets,'H2: actual failed patches, re-run public hint secondary only')
    for path in out.iterdir():
        plan.pin(path)
    for name in ('legacy','repairs','probe'):
        plan.pin(Path('research/phase_t1')/(name+'.py'))
    args=['--data',out,'--prefix',assets/'icarus','--valid',out/'valid.jsonl','--panel','dev']
    plan.job('legacy-base','probe','15',args)
    for method in ('repair','feedback','design','reference'):
        train=d/(method+'.jsonl')
        plan.pin(train)
        for seed in (21,22,23):
            src=storage/'runs'/f'h1-{method}-{seed}'/'model/step-0112'
            plan.job(f'legacy-{method}-{seed}','probe','15',[*args,'--adapter',src,'--training',train])
    plan.save(storage/'plans/legacy.json')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('storage','assets'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    prepare(a.storage,a.assets)

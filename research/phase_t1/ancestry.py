"""Sensitivity to shared upstream parents in the post-hoc failure panel."""
import argparse
from collections import Counter
from pathlib import Path
from .receipts import rows,read,sha
from .public_tables import write


def export(root,assets,out):
    data=root/'data'
    path=assets/'data/pilot-v4/train.jsonl'
    assert sha(path)==read(data/'history-v1/manifest.json')['train_source']
    trials={x['trial']:x for x in rows(path)}
    train=[trials[x['parent']]for x in rows(data/'history-v1/lineage.jsonl')]
    legacy=rows(data/'history-legacy-v1/lineage.jsonl')
    dev=rows(data/'history-legacy-v1/dev.jsonl')
    codes={}
    results=[]
    for i,x in enumerate(dev):
        meta=legacy[i//2]
        assert x['id'].startswith(meta['key']+'-')
        item=trials[meta['trial']]
        assert item['trial'] not in {r['trial'] for r in train}
        results.append(dict(i=i,episode=codes.setdefault(item['trial'],len(codes)),
            parent_shared=item['parent'] in {r['parent']for r in train},
            earlier_start_shared=item['initial'] in {r['initial']for r in train},
            final_shared=item['answer'] in {r['answer']for r in train},
            contract_shared=item['task'] in {r['task']for r in train}))
    write(out,'legacy-links',results)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('storage','assets','out'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    export(a.storage,a.assets,a.out)

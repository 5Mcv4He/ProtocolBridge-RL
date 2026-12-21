"""Local replay of engineering verdicts without a language model or policy access."""
import argparse
from collections import Counter
import json
from pathlib import Path
from .receipts import read,rows,sha
from .verify import grade
from .native import assess


def review(storage,assets,stage):
    stats=Counter()
    unique=set()
    for receipt in sorted((storage/'runs').glob('*/done.json')):
        job=read(receipt)['job']
        if job['module'] not in ('score','probe'):
            continue
        args=job['args']
        locked='--release' in args
        if locked!=(stage=='locked'):
            continue
        d=receipt.parent/'model'
        setup=read(d/'setup.json')
        panel=Path(args[args.index('--data')+1])
        assert sha(panel/'manifest.json')==setup['receipt']
        files=read(panel/'manifest.json')['files']
        items=[]
        for split in setup['panels']:
            path=panel/(split+'.jsonl')
            assert sha(path)==files[split]
            items.extend(rows(path))
        if job['module']=='score':
            judge=grade
        elif 'native' in setup['panels']:
            judge=assess
        else:
            from .probe import stereo
            judge=stereo
        assert sha(d/'cases.jsonl')==read(d/'result.json')['cases']
        for x,y in zip(items,rows(d/'cases.jsonl'),strict=True):
            assert x['id']==y['id'] and x['contract']==y['contract']
            result=judge(x,y['output'],assets/'icarus')
            assert not result['timeout']
            assert all(result[k]==y[k] for k in result if k!='seconds'),(job['name'],x['id'])
            unique.add((x['contract'],y['output']))
            stats[result['category']]+=1
        stats['runs']+=1
        if stats['runs']%10==0:
            print(dict(stats),flush=True)
    return dict(stats,distinct_program_contract_pairs=len(unique))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=('development','locked'))
    for k in ('storage','assets','out'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    result=review(a.storage,a.assets,a.stage)
    print(result)
    with a.out.open('x') as f:
        json.dump(result,f,indent=2)

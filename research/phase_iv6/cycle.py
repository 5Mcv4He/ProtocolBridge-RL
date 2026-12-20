"""Recompute calibration coverage from a sealed prefix and audit targeted public gaps."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json

from . import ownership, preserve, receipts, review, renewal, stability
from .calibration import DATA
from .coverage import ROOT, read, digest, require

WAVE1 = '8d60fc204f1ce983629c9ce5b106a70dec5f02da5951aa0f95af0cf6344808bd'
PINS = {1413: WAVE1, 2698: '136e838476dd1bdddf6661b7030e7db5af98107e318994c9bea4a3b0eee6a776'}
OWNERSHIP = '3842b12637c0f92cf34ac414b0864decc7ab20dae111fc900bd43e60c5928d63'


def investigate(docs, prefix=None):
    sources = {}
    for source,trial in review.AUDITED.items():
        d = docs[trial]
        require(sha256(d['submission'].encode()).hexdigest()==source==d['audit']['source']
                and d['terminal']['reward']==0
                and any(x['source_sha256']==source and x['reward']==1 for x in d['public'].values()),
                'Missing audited disagreement')
        sources[source] = d['submission']
    p = DATA/'ownership.jsonl'
    require(digest(p)==OWNERSHIP,'Changed ownership challenge')
    src = sources[ownership.SECOND]
    cases = ownership.programs(src)
    results = ownership.controls(prefix,src)
    for row,((kind,w,v),status) in zip(read(p),results.items(),strict=True):
        tb,vec,_ = ownership.material(w,v)
        program = ownership.strip_comments(cases[kind])
        require(row['title']==f'{kind}-{int(w)}-{int(v)}' and row['observation']['status']==status
                and all(row[k]==sha256(raw.encode()).hexdigest() for k,raw in
                        [('bench',tb),('vectors',vec),('source',program)]),'Different restart evidence')
        if status=='counterexample':
            require(row['observation']['index']==3 and row['observation']['actual']=='11111100011',
                    'Incorrect VCS event')
    return dict(restart=Counter(results.values()),
                mask=Counter(preserve.controls(prefix,sources[preserve.THIRD]).values()))


def run(history,n=1413,prefix=None,simulate=False):
    path = DATA/f'through-{n:04}.jsonl'
    require(digest(history)==json.loads((ROOT/'intake.json').read_text())['history'],'History changed')
    require(n in PINS and digest(path)==PINS[n],'Unknown campaign')
    totals = receipts.inspect(DATA,path,PINS[n])
    rows = [r for b in read(path) for r in read(DATA/b['batch']/'results.jsonl')]
    require(len(rows)==n and stability.rates(rows)==totals['counts'],'Result drift')
    original = list(read(ROOT/'original.jsonl'))
    before = list(read(history))
    progress = stability.progress(original,before,rows)
    cells = progress.pop('cells')
    remain = list(renewal.allocation(original,before,rows))
    require(len(cells)==1471 and len(remain)==progress['remaining'],'Changed coverage frame')
    counts = Counter(j['config'] for j in remain)
    require(all(counts[x['config']]==x['needed'] for x in cells),'Unbalanced assignment')
    result = dict(totals,coverage=progress,
                  planned_tokens=sum(j['estimate'] for j in remain),
                  reached_three=sum(x['reviewed']>=3 for x in cells))
    if simulate:
        docs = {d['slot']['trial']:d for b in read(path) for d in read(DATA/b['batch']/'sessions.jsonl')
                if d['slot']['trial'] in review.AUDITED.values()}
        result['challenges'] = investigate(docs,prefix)
        if n==2698:
            from .partial import diagnose
            row, = [d for d in read(DATA/'core-2565-2661/sessions.jsonl') if d['schema']=='timeout-scope-1']
            result['inconclusive'] = dict(diagnose(row,prefix))
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('history',type=Path)
    parser.add_argument('--n',type=int,choices=list(PINS),default=1413)
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.history,args.n,args.prefix,args.simulate),indent=2))

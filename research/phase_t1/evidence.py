"""Derive aggregate audit evidence for this study, never copy a raw session file."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import statistics as st
from .receipts import read,rows,sha


def stats(v):
    v=sorted(v)
    def q(frac):
        z=frac*(len(v)-1)
        i=int(z)
        return v[i]+(z-i)*(v[math.ceil(z)]-v[i])
    return dict(total=sum(v),min=v[0],p50=q(.5),p95=q(.95),max=v[-1])


def write(folder,name,obj):
    with (folder/name).open('x') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write('\n')


def summary(root,dest):
    audit=root/'audit'
    data=root/'data'
    runs=root/'runs'
    history=read(audit/'history-v2/summary.json')
    assert history['records']==13220 and history['classifications']['candidate']==2338
    assert history['providers']=={'deepseek-flash':2338}
    write(dest,'history.json',history)
    exposure=read(audit/'overlap-v3.json')
    catalog={}
    for key,f in exposure['files'].items():
        catalog[key]={k:f[k]for k in ('sha','n','prompts','labels','contracts')}
        for field in ('prompts_n','labels_n'):
            catalog[key][field]=stats(f[field])
    overlap=Counter()
    for k,v in exposure['comparisons'].items():
        for col in v:
            assert col in ('obj-obj','behavior-behavior','contract-contract','surface-surface','self_train')
            if col=='self_train':
                assert 'format' in k
            overlap[col]+=1
    checks=read(data/'panel-v1/freeze.json')
    short=read(audit/'shortcut.json')['results']
    diagnostic={}
    for level in sorted({x['level']for x in short}):
        v=[x for x in short if x['level']==level]
        diagnostic[level]=dict(n=len(v),correct=sum(x['reward']==1 for x in v),
                  unique=sum(x['compatible']==1 and x['target_in_set']for x in v))
    profiles={d.name:sha(d/'manifest.json')for d in sorted(data.iterdir()) if (d/'manifest.json').exists()}
    legacy=read(data/'history-legacy-v1/manifest.json')
    h1=read(data/'history-v1/manifest.json')
    policy=read(root/'release/keys.json')
    assert len(policy['candidates'])==len(list((root/'release').glob('*.opened')))
    panels=Counter(x[0] for x in policy['candidates'])
    counts=Counter()
    for file in rows(data/'history-v1/lineage.jsonl'):
        counts[file['parent']]+=1
    write(dest,'datasets.json',dict(catalog=catalog,manifest_ids=profiles,freeze=checks,
          blocked=read(data/'blocked-v1/freeze.json'),source_panels=panels,
          roster_sha=policy['roster'],release_sha=sha(root/'release/keys.json'),
          comparisons=len(exposure['comparisons']),nonempty_columns=overlap,polarity=diagnostic,
          history_selection=h1['counts'],history_parents=len(counts),
          legacy={k:legacy[k]for k in ('counts','distinct_parents','distinct_tasks','changed_outputs')}))
    probes={}
    for name in ('loss3','projection-r2'):
        paths=runs/name
        assert read(paths/'guard.json')['exit_code']==0
        xs=[json.loads(s) for s in (paths/'console.log').read_text().splitlines() if s.startswith('{')]
        assert len(xs)==12
        probes[name]={k:stats([abs(x[k]) for x in xs])for k in xs[0] if k!='dtype'}
    write(dest,'checks.json',dict(replication=read(audit/'replica.json'),projection=probes,
          adam=read(audit/'adam.json'),cached_sampling=read(audit/'cache-replay.json'),
          rollout_verification=read(audit/'rescore.json'),development=read(audit/'regrade-dev.json'),
          locked=read(audit/'regrade-locked.json')))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('storage','dest'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    summary(a.storage,a.dest)

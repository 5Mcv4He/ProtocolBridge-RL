"""Verify the published research cut offline. Rescoring needs local EDA tools."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
import re

from research.phase_iii.exchange import replay
from .activity import Activity
from .storage import Storage
from .assets import require, pin
from .factory import Job, strip_comments, identity
from .sequences import Sequence, Guided

ROOT=Path(__file__).resolve().parents[2]/'experiments/phase-vi'


def rows(name,root=ROOT):
    path=root/(name+'.ndjson')
    data=path.read_bytes()
    require(sha256(data).hexdigest()==json.loads((root/'pins.json').read_text())[path.name],
            'Corrupt research batch')
    return list(map(json.loads,data.splitlines()))


def task(row):
    cls={'storage':Storage,'shortest':Sequence,'prefix':Guided,'switching':Activity}.get(row['job']['kind'],Job)
    job=cls(**row['job'])
    for name,parent in zip(['ref','second'],job.parents):
        require(pin(getattr(job,name))==parent['sha'],'Bad parent')
    return job


def review(rescore=False):
    batches={r['batch']:r for r in rows('batches')}
    trials=rows('trials')
    controls={r['trial']:r for r in rows('controls')}
    stats=defaultdict(Counter)
    seen=set()
    for doc in trials:
        obs=replay(doc)
        trial=obs['trial']
        require(trial not in seen,'Duplicate launch')
        seen.add(trial)
        control=controls[trial]
        job=task(control)
        gate=control['gate']
        batch=control['batch']
        key=('seq_'+identity(['fresh-v1',job.kind,pin(job.ref),pin(job.second)])[:20]
             if batch=='clock' else job.name)
        require(key==obs['task']==gate['name'] and obs['spec']==gate['spec'] and
                gate['parents']==job.parents and gate['start']==obs['initial'] and
                [x[0] for x in gate['results']]==[0,1],'Broken gate')
        c=stats[batch]
        c['launches']+=1
        c['pass']+=obs['reward']==1
        c['fail']+=obs['reward']==0
        c['null']+=obs['reward'] is None
        for k in ('submitted','requests','tests','tokens','cache_tokens','submitted_untested',
                  'repair_opportunity_chain','regression_observed','seconds','grade_seconds'):
            c[k]+=obs[k] or 0
        for call in doc['calls']:
            usage=call['response']['usage']
            c['cold_micro_cny']+=2*usage['prompt_tokens']+8*usage['completion_tokens']
        if rescore and obs['submitted']:
            text=doc['submission']
            if batch=='design' and re.search(r'\$(signed|unsigned)\b',strip_comments(text)):
                result=(None,'invalid_submission',{})
            else:
                result=job.grade(text)
            require(result==(obs['reward'],obs['category'],control['metrics']),trial+' differs')
    require(seen==controls.keys() and stats.keys()==batches.keys(),'Unreconciled identities')
    for b,s in stats.items():
        batch=batches[b]
        require(s['launches']==batch['enrolled'] and s['tokens']==batch['cost']['tokens'] and
                s['cold_micro_cny']==batch['cost']['undiscounted_micro_cny'],'Unreconciled usage')
    return dict(batches=stats,totals=sum(stats.values(),Counter()))


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('--rescore',action='store_true')
    args=cli.parse_args()
    print(json.dumps(review(args.rescore),sort_keys=True))

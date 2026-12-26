"""Export from a completed offline queue. Fail closed on interruptions or stale plans."""
from pathlib import Path
import json
import sys
from research.phase_vi.assets import require
from research.phase_vi.pipeline import read
from ..archive import digest,save
from .holdout import REPORT


def project(root,name):
    path=root/name
    guard=read(path/'guard.json')
    doc=read(path/'result.json')
    cfg=read(root/(name+'.json'))
    require(not guard['guard_stop'] and guard['exit_code']==0 and
            cfg==doc.get('config',doc.get('plan')),'Failed or mismatched run')
    summary={'run':name,'result':doc,'peak_rss':guard['peak_rss'],'duration':guard['seconds']}
    if 'scores' in doc:
        summary['result']['scores']={k:v['logp'] for k,v in doc['scores'].items()}
    if 'rows' in doc:
        outputs=[json.loads(r) for r in (path/'outputs.ndjson').read_text().splitlines()]
        for row,out in zip(doc['rows'],outputs,strict=True):
            ids=out.pop('ids')
            require(row==out and len(ids)==row['tokens'],'Lost decoded output')
        require(sum(x['tokens'] for x in outputs)==doc['generated'],'Token drift')
        summary['grade']=read(path/'grade.json')
    if 'adapter' in doc:
        require(doc['adapter']==digest(path/'final/adapters.safetensors'),'Weight drift')
        steps=[json.loads(r) for r in (path/'steps.ndjson').read_text().splitlines()]
        require(all(j==s['step'] and s['delta_l2']>0 for j,s in enumerate(steps,1)) and
                len(steps)==(doc['steps'] if 'steps' in doc else doc['trained']//4),'Incomplete fit')
        summary['updates']=len(steps)
        summary['ledger']=digest(path/'steps.ndjson')
    return summary


def freeze(root,series):
    items=[r.split(':')[0] for r in (root/(series+'.run')).read_text().split()]
    require(len(set(items))==len(items),'Duplicate work')
    runs=[project(root,name) for name in items]
    save(REPORT/(series+'.ndjson.gz'),runs)
    print(series,len(runs),sum(round(r['duration']) for r in runs))


if __name__=='__main__':
    for key in sys.argv[2:]:
        freeze(Path(sys.argv[1]),key)

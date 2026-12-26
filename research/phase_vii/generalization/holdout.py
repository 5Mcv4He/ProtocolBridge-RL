"""Reconstruct cross-source counterfactual successes. All four variants share a parent."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
from ..archive import ROOT,load,digest
from .pins import contexts,generate
from .cores import CORES
from research.phase_vi.assets import require
from research.phase_vi.pipeline import read,write

REPORT=ROOT/'generalization'
PARENTS=('eval15','eval15-712-direct','eval15-712-binding','transfer15-select',
         'transfer15-both','eval15-942-direct','eval15-942-binding')


def rates(panel,entries):
    tests=contexts(panel)
    groups=defaultdict(set)
    for j,row in enumerate(panel):
        groups[row['family']].add(j)
    require(len(groups)==6 and all(len(ids)==8 for ids in groups.values()),'Imbalanced hardware')
    summary={}
    for doc in entries:
        name=doc['plan']['parent']
        require(name not in summary and doc['logp'].keys()==tests.keys(),'Incomplete adapter panel')
        observed={}
        for mode,qs in tests.items():
            observed[mode]=[int(a<b)==q['truth'] for (a,b),q in zip(doc['logp'][mode],qs,strict=True)]
        out={}
        for tag,idx in [('all',range(len(panel))),*groups.items()]:
            hits={mode:sum(v[4*i+j] for i in idx for j in range(4)) for mode,v in observed.items()}
            for key,modes in [('both',('direct','reverse')),('wider',('direct','reverse','field','hex')),
                              ('joint',('direct','reverse','select'))]:
                hits[key]=sum(all(observed[m][4*i+j] for m in modes for j in range(4)) for i in idx)
            out[tag]=dict(parents=len(idx),**hits)
        summary[name]=out
    return summary


def audit(doc,hardware=False):
    parents={r['run']:r for r in load('learning')}
    panel=doc['panel']
    prior={p for r in load('wave') for p in r['parents']}
    prior.update(x['task'] for x in load('transfer'))
    seen={tuple(sorted(r['pair'])) for k in ('wave','transfer') for r in load(k)}
    for row in panel:
        key=tuple(sorted(row['pair']))
        require(not prior.intersection(row['parents']) and key not in seen and key[0]!=key[1],
                'Duplicate file or unordered byte pair')
        seen.add(key)
    require(len({x['sha'] for x in doc['audit'] if x['errors']})==12,'Missing negative')
    source={c.name:c for c in CORES}
    for r in doc['audit']:
        c=source[r['source']]
        require(r['ref']==pin_source(c.rtl()) and r['sha']==pin_source(c.rtl([r['defect']])),
                'Source drift')
    if hardware:
        fresh,receipts=generate()
        require(fresh==panel,'Regenerated samples changed')
        for x,y in zip(receipts,doc['audit'],strict=True):
            require(all(x[k]==y[k] for k in x if k!='seconds'),'Regenerated trace drift')
    source=dict(panel=panel,audit=doc['audit'],test=contexts(panel))
    h=pin_source(json.dumps(source,sort_keys=True,ensure_ascii=False)+'\n')
    for item in doc['runs']:
        cfg=item['plan']
        require(cfg['input']==h and cfg['code']==digest(Path(__file__).with_name('apply.py')) and
                cfg['adapter']==parents[cfg['parent']].get('adapter'),'Wrong model or prompt')
    result=rates(panel,doc['runs'])
    require(set(result)==set(PARENTS),'Missing models')
    return result


def pin_source(text):
    from hashlib import sha256
    return sha256(text.encode()).hexdigest()


if __name__=='__main__':
    report=audit(read(REPORT/'sources.json'),'--simulate' in sys.argv)
    for key,d in report.items():
        print(key,d['all'])

"""Can lossless zero padding alone change which model patch gets delivered?"""
from collections import Counter,defaultdict
from pathlib import Path
import sys
from . import selection
from research.phase_vi.pipeline import write
from research.phase_vi.assets import require

VIEWS={'two':('00','01'),'three':('000','001'),'different':('4','7'),
       'adjacent':('165','166'),'renamed':('000','001')}


def data(panels):
    display=selection.data(panels,[])['test']
    reduced={}
    mapping=defaultdict(list)
    for key in sorted(display):
        if not key.endswith('/raw/regular'):
            continue
        for t in display[key]:
            for mode,(a,b) in VIEWS.items():
                text=t['text']
                for prefix in ['A=','B=','Measured: ']:
                    p=text.index(prefix)+len(prefix)
                    require(text[p] in '01' and text[p+1] in ' .','Not a one-bit trace')
                    text=text[:p]+(a,b)[int(text[p])]+text[p+1:]
                if mode=='renamed':
                    text=text.replace('Measured:','Observed:')
                info=(mode,t['truth'])
                require(reduced.setdefault(text,info)==info,'Contradictory labels')
                mapping[text].append(dict(t,series=key.split('/')[0]))
    groups=defaultdict(list)
    for text,(mode,y) in sorted(reduced.items()):
        groups[mode].append(dict(text=text,truth=y))
    return dict(test=dict(groups)),mapping


def audit(runs,parents,panels,origins):
    from .review import model,check_scores
    doc,mapping=data(panels)
    previous={r['run']:r['result'] for r in parents if 'adapter' in r['result']}
    grades={s:{r['run']:{y['id']:y['passed'] for y in r['grade']['rows']} for r in cohort}
            for s,cohort in origins.items()}
    require(len(runs)==4 and {r['run'] for r in runs}=={'encode-'+name for name in previous},'Missing run')
    results={}
    for run in runs:
        scores=model(run,{'encoding.json':doc},'reread')
        cfg=scores['config']
        prev=previous[cfg['parent']]
        require(run['run']=='encode-'+cfg['parent'] and scores['weights']==prev['weights']
                and cfg['adapter']==prev['adapter'],'Incorrect fit')
        stats={}
        for mode,items in doc['test'].items():
            b=Counter()
            pairs=defaultdict(list)
            for item,good in zip(items,check_scores(items,scores['scores'][mode]),strict=True):
                b.update(unique=1,match=good)
                for t in mapping[item['text']]:
                    s=t['series']
                    pairs[s,t['idx']].append(good)
                    if not t['flip']:
                        p=panels[s][t['idx']]
                        y=[grades[s][f"{s}-{p['seed']}-{a}"][p['id']] for a in ('constant','joint')]
                        label=t['truth']^t['swap']
                        b.update(n=1,oracle=y[label],delivered=y[label^int(not good)],correct=good)
            require(all(len(x)==4 for x in pairs.values()) and len(pairs)==106,'Incomplete pair')
            b.update(pairs=len(pairs),consistent=sum(all(x) for x in pairs.values()))
            stats[mode]=b
        results[run['run']]=stats
    return results


if __name__=='__main__':
    from .qualification import files
    doc,_=data({s:files(s+'-panel') for s in ['twin','other']})
    write(Path(sys.argv[1])/'encoding.json',doc)
    print({k:len(v) for k,v in doc['test'].items()})

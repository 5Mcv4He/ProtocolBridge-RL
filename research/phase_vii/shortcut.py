"""Read only displayed numbers, or also the adjacent label. No RTL access."""
import re
from .evidence import cases
from .archive import load
from research.phase_vi.assets import require


def choose(text):
    a,b = re.findall(r'\b([AB])=(\d{3})\b',text)
    measurement = re.search(r'Measured: (\d{3})\.',text)[1]
    require(a[1]!=b[1] and measurement in (a[1],b[1]), 'Nonidentifying observation')
    position = int(measurement==b[1])
    label = 'AB'.index((a,b)[position][0])
    return position,label


def audit():
    panel = [r for r in load('wave') if r['split']=='external']
    local = list(load('learning'))
    api = {(r['mode'],r['i']):{'A':0,'B':1}.get(r['answer'].strip()) for r in load('single')}
    result = {}
    for mode in ('direct','reverse'):
        key = 'external-'+mode
        caseset = [x for r in panel for x in cases(r,mode)]
        position,label = zip(*(choose(x['text']) for x in caseset),strict=True)
        require(all(x['truth']==y for x,y in zip(caseset,label,strict=True)),'Decoder drift')
        pred = {r['run']:r['scores'][key]['prediction'] for r in local if key in r['scores']}
        pred['single'] = [api[key,i] for i in range(len(caseset))]
        result[key] = dict(n=len(caseset),position_accuracy=sum(p==q for p,q in zip(position,label)),
            matches_position={k:sum(p==q for p,q in zip(v,position,strict=True)) for k,v in pred.items()})
    return result

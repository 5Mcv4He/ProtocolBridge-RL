"""Controlled report rendering and matched report diversity intervention."""
from random import Random
from ..archive import load
from ..evidence import cases
from .pins import contexts
from research.phase_vi.assets import require


def render(text,flags):
    if flags&1:
        text=text.replace('Predicted RTL output byte:', 'Expected pin sample:')
    if flags&2:
        text=text.replace('Measured:', 'Scope reads')
    if flags&4:
        text=text.replace('A=', 'revision A=').replace('B=', 'revision B=')
    if flags&8:
        text=text.replace('=', ': ')
    return text


def reports(panel):
    base=contexts(panel)
    tests={str(k):[dict(x,text=render(x['text'],k)) for x in base['reverse']] for k in range(16)}
    require([r['text'] for r in tests['15']]==[r['text'] for r in base['field']],'Rendering drift')
    tests['direct']=base['direct']
    tests['novel']=[dict(x,text=x['text'].replace('Predicted RTL output byte:', 'Bus logs:').replace(
        'Measured:', 'Captured').replace('A=', 'port A -> ').replace('B=', 'port B -> '))
        for x in base['reverse']]
    training=[r for r in load('wave') if r['split']=='fit'][:160]
    order=[(side,pattern) for side in ('direct','reverse') for pattern in (0,1,2,4,8) for _ in range(16)]
    Random(8352).shuffle(order)
    train={'plain':[],'separate':[]}
    for row,(side,flags) in zip(training,order,strict=True):
        for x in cases(row,side):
            train['plain'].append(x)
            train['separate'].append(dict(x,text=render(x['text'],flags)))
    return dict(train=train,test=tests)

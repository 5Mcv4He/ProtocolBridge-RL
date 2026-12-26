"""Fresh counterfactual. Swap the displayed slot order on only one program."""
from pathlib import Path
import sys
from .archive import load
from .windows import windows, route
from research.phase_vi.pipeline import write
from research.phase_vi.assets import require


def crossed(row, reverse_first):
    for first,other in zip(windows(row,'raw'),windows(row,'reordered'),strict=True):
        require(first['truth']==other['truth'],'Bad correspondence')
        a,b = (other,first) if reverse_first else (first,other)
        left = a['text'].split(' | ')[0]
        right = b['text'].split(' | ')[1]
        yield dict(first,text=left+' | '+right,mode='crossA' if reverse_first else 'crossB')


def layout(panel,new):
    fit = [r for r in panel if r['split']=='fit'][:160]
    data = route(panel,new)
    test = {k:v for k,v in data['test'].items() if k.endswith(('raw','reordered'))}
    for name,flip in [('crossA',True),('crossB',False)]:
        test['window-'+name]=[q for r in new for q in crossed(r,flip)]
    train = dict(route=data['train']['route'],
                 interleave=[q for i,r in enumerate(fit)
                             for q in windows(r,'raw' if i%2 else 'reordered')])
    held = {x['text'] for group in test.values() for x in group}
    require(len(held)==len(new)*16 and all(
        x['text'] not in held for group in train.values() for x in group), 'Overlapping windows')
    return dict(train=train,test=test)


if __name__=='__main__':
    write(Path(sys.argv[1]),layout(list(load('wave')),list(load('transfer'))))

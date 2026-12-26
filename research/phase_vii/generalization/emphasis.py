"""Mechanism control for full RTL repair: reweight exactly the same number of tokens."""
from collections import Counter
from pathlib import Path
import sys
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write
from . import applied,returnrtl


def data():
    tests=returnrtl.data()[0]['test']+applied.data(True)['test']
    require(len({t['id'] for t in tests})==len(tests)==88,'Overlapping evaluation')
    return dict(test=tests)


def locate(text,pieces):
    """Mark every label token overlapping the RHS and an equal-length control."""
    require(text==''.join(pieces) and all(pieces),'Tokenizer boundary mismatch')
    lo=text.index(' = ',text.index('\nassign '))+3
    hi=text.index(';',lo)
    ref=text.index('always @',hi)
    position=0
    ids=[]
    start=None
    for i,part in enumerate(pieces):
        end=position+len(part)
        if end>lo and position<hi:
            ids.append(i)
        if position<=ref<end:
            start=i
        position=end
    n=len(ids)
    require(n>0 and start is not None and start>ids[-1] and start+n<len(pieces),'Control overlap')
    return dict(gate=ids[0],body=start,n=n,total=len(pieces)+1,answer=pin(text))


def grade(rows):
    return dict(legacy=returnrtl.grade(rows[:56]),fresh=applied.grade(rows[56:],True))


def analysis(runs,get,validate):
    from .review import model,paired_difference
    from ..archive import digest
    train=returnrtl.synthetic()[0]
    test=data()
    prior={r['run']:r for r in get('returnrtl.ndjson.gz')}
    fresh={r['run']:r for r in get('appliedfull.ndjson.gz')}
    names={f'emphasis-{s}-{a}' for s in (712,942) for a in ('gate','body')}
    require(len(runs)==4 and {r['run'] for r in runs}==names,'Missing experiment')
    rows={}
    markers=runs[0]['result']['markers']
    for m,v in zip(markers,train['mixed'],strict=True):
        require(pin(v['answer'])==m['answer'] and 0<m['gate']<m['gate']+m['n']<=m['body'] and
                m['body']+m['n']<m['total'],'Invalid training spans')
    for r in runs:
        x=model(r,{'returnrtl-fit.json':train,'emphasis-test.json':test},'weighted_fit')
        cfg=x['plan']
        orig=prior[f"returnrtl-{cfg['seed']}-mixed"]['result']
        require(r['run']==f"emphasis-{cfg['seed']}-{cfg['focus']}" and cfg['factor']==8
                and cfg['arm']=='mixed' and cfg['size']=='15' and cfg['lr']==5e-5 and
                cfg['short_tokens']==cfg['max_tokens']==1280 and 'adapter' not in cfg
                and x['markers']==markers and x['weights']==orig['weights']
                and x['labels']==orig['labels']==sum(v['total'] for v in markers)
                and x['fit_prompt']==orig['fit_prompt'] and x['loss_check']<1e-4 and
                cfg['helper']==digest(Path(__file__).with_name('module_fit.py')) and
                cfg['mask']==digest(Path(__file__)),'Training drift')
        if validate:
            require(grade(x['rows'])==r['grade'],'Grading drift')
        rows[r['run']]=r['grade']['legacy']['rows']+r['grade']['fresh']['rows']
        for t,y,g in zip(test['test'],x['rows'],rows[r['run']],strict=True):
            require(t['id']==y['id']==g['id'] and pin(y['text'].strip())==g.get('response',g.get('source')),
                    'Response drift')
    out={}
    for seed in (712,942):
        hist=prior[f'returnrtl-{seed}-mixed']['grade']['rows']+fresh[f'appliedfull-{seed}-mixed']['grade']['rows']
        x,y=(rows[f'emphasis-{seed}-{arm}'] for arm in ['body','gate'])
        selected={}
        for i,t in enumerate(test['test']):
            require(t['id']==hist[i]['id'],'Mismatched benchmark')
            tag=('controller/' if i<56 else 'new/')+t['id'].split('/')[-1]
            selected.setdefault(tag,[]).append(i)
        stats={}
        for tag,idx in selected.items():
            groups=[dict(group=test['test'][i].get('group',test['test'][i]['id'].split('/')[0])) for i in idx]
            a,b,c=[[run[i]['passed'] for i in idx] for run in (hist,x,y)]
            effects=paired_difference(groups,b,c)
            stats[tag]=dict(n=len(idx),uniform=sum(a),body=sum(b),gate=sum(c),**effects)
            if tag.startswith('new/'):
                stats[tag]['both']=[sum(z[j] and z[j+1] for j in range(0,len(idx),2)) for z in (a,b,c)]
        out[str(seed)]=stats
    return dict(boosted=sum(m['n'] for m in markers),tokens=sum(m['total'] for m in markers),scores=out)


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        write(d/'emphasis-test.json',data())
    else:
        result=grade(read(d/'result.json')['rows'])
        write(d/'grade.json',result)
        print(d.name,[sum(v['passed'] for v in r['rows']) for r in result.values()])

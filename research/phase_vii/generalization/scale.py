"""One paired fit per model size, reused files from the 1.5B arm are never new trials."""
from collections import Counter
from pathlib import Path
import sys
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write
from . import returnrtl,native,compound,applied


def parts():
    return [('appliedfull',applied.data(True)['test']),('native',native.data()['test']),
            ('compound',compound.data()['test'])]


def data():
    tests=[dict(id=k+'/'+t['id'],prompt=t['prompt']) for k,rows in parts() for t in rows]
    require(len({r['prompt'] for r in tests})==len(tests)==100,'Conflicting prompt')
    return dict(test=tests)


def grade(rows):
    by={}
    start=0
    for name,items in parts():
        subset=rows[start:start+len(items)]
        for t,y in zip(items,subset,strict=True):
            require(y['id']==name+'/'+t['id'],'Mismatched question')
        outputs=[dict(y,id=t['id']) for t,y in zip(items,subset,strict=True)]
        if name=='appliedfull':
            by[name]=applied.grade(outputs,True)
        elif name=='native':
            by[name]=native.grade(outputs)
        else:
            by[name]=compound.grade(outputs)
        start+=len(items)
    require(start==len(rows),'Unexpected extra results')
    return by


def tally(rows,checks,merged):
    out={}
    start=0
    for name,items in parts():
        for t,g,y in zip(items,checks[name]['rows'],rows[start:start+len(items)],strict=True):
            require(g['id']==t['id'] and y['id']==(name+'/' if merged else '')+t['id'] and
                    pin(y['text'].strip())==g.get('response',g.get('source')),'Reply drift')
            role=t['id'].split('/',1)[1] if name=='native' else t['id'].split('/')[-1]
            b=out.setdefault(name+'/'+role,Counter())
            b.update(n=1,length=y['stop']=='length',passed=g['category']=='pass')
        start+=len(items)
    return out


def analysis(series,runs,get,validate):
    from .review import model
    training=returnrtl.synthetic()[0]
    by={'05scale':'05','3scale':'3'}[series]
    keys={'base','712-mixed','712-explicit'}
    require(len(runs)==3 and {r['run'] for r in runs}=={series+'-'+k for k in keys},'Missing fit')
    result={}
    weights=set()
    for r in runs:
        x=model(r,{'returnrtl-fit.json':training,'scale-test.json':data()},'module_fit')
        cfg=x['plan']
        weights.add(x['weights'])
        require(cfg['size']==by and cfg['arm']==r['run'].split('-')[-1] and cfg['lr']==5e-5 and
                cfg['max_tokens']==cfg['short_tokens']==1280 and 'start' not in cfg and
                (cfg['arm']=='base' or cfg['seed']==712),'Changed conditions')
        if validate:
            require(grade(x['rows'])==r['grade'],'Grading drift')
        result[r['run']]=tally(x['rows'],r['grade'],True)
    require(len(weights)==1,'Mixed models')
    parent={}
    for name,_ in parts():
        parent[name]={r['run'].split('-',1)[1]:r for r in get(name+'.ndjson.gz')}
    for key in sorted(keys):
        rows=[]
        grades={}
        for name,_ in parts():
            run=parent[name][key]
            rows.extend(run['result']['rows'])
            grades[name]=run['grade']
            require(run['result']['weights'] not in weights,'Duplicate model')
        result['reused-15-'+key]=tally(rows,grades,False)
    return result


if __name__=='__main__':
    dest=Path(sys.argv[1])
    if len(sys.argv)>2:
        write(dest/'scale-test.json',data())
    else:
        doc=grade(read(dest/'result.json')['rows'])
        write(dest/'grade.json',doc)
        print(dest.name,[sum(r['category']=='pass' for r in d['rows']) for d in doc.values()])

"""Standard-library reanalysis. No weights or original submissions required."""
import csv,json,math,random,statistics as st
from pathlib import Path
from collections import defaultdict,Counter
import sys

def read(root,name):
    with (root/(name+'.csv')).open() as f:return list(csv.DictReader(f))

def group(rows,key):
    out=defaultdict(list)
    for x in rows:out[x[key]].append(x)
    return out

def stats(v):
    a=sorted(v)
    return dict(n=len(a),mean=st.mean(a),median=st.median(a),p99=a[int(.99*len(a))],maximum=max(a)) if a else None

def paired(a,b):
    assert a.keys()==b.keys() and a
    wins=sum(b[k]>a[k]for k in a)
    losses=sum(b[k]<a[k]for k in a)
    by=defaultdict(list)
    for k in a:by[k[0]].append(b[k]-a[k])
    blocks=[(sum(v),len(v))for k,v in sorted(by.items())]
    rng=random.Random(926)
    boot=[]
    for i in range(4000):
        sample=rng.choices(blocks,k=len(blocks))
        boot.append(sum(x for x,n in sample)/sum(n for x,n in sample))
    boot.sort()
    return dict(n=len(a),objects=len(by),before=sum(a.values()),after=sum(b.values()),wins=wins,
                losses=losses,delta=(wins-losses)/len(a),interval=[boot[100],boot[3900]])

def budgets(jobs):
    """Training loop counts. Agent samples count individual actions, not episodes."""
    by=defaultdict(list)
    for x in jobs:
        kind=x['kind']
        if not x['steps']:continue
        if kind=='fit':key='repair-sft'
        elif kind=='agent':
            key='diagnosis-'+('rl' if int(x['episodes']) else 'dpo' if x['method']=='dpo' else 'sft')
        else:
            key='repair-'+('rl' if x['samples'] else 'continue' if x['method']=='chosen'
                           else 'reverse' if x['method']=='reverse' else 'dpo')
        by[key].append(x)
    out={}
    for key,rows in by.items():
        out[key]=dict(n=len(rows),peak=max(int(x['peak'])for x in rows),
            **{k:sum(float(x[k]or 0)for x in rows)for k in
               ('tokens','answers','steps','wall','seconds','ref_seconds','ref_tokens','samples','episodes','generated')})
    return out

def summarize(root):
    jobs={x['name']:x for x in read(root,'jobs')}
    formal=[x for k,x in jobs.items() if 'smoke' not in k]
    totals={}
    for kind,rows in group(formal,'kind').items():
        totals[kind]=dict(n=len(rows),**{k:sum(float(x[k] or 0)for x in rows)
            for k in ('wall','seconds','steps','tokens','answers','samples','episodes','generated','generation','verification')})
    runs={}
    indicators=defaultdict(dict)
    for name,rows in group(read(root,'cases'),'run').items():
        assert len(rows)==(600 if name.startswith('locked-')else 192)
        vals=defaultdict(list)
        by=defaultdict(dict)
        for x in rows:
            k=(x['object'],x['group'],x['side'])
            v=int(x['reward']=='1')
            assert bool(x['reward'])==(x['executable'] in ('1','True'))
            if x['reward']:assert v==int(x['errors']=='0')
            if x['new_errors']:
                assert int(x['errors'])==int(x['old'])-int(x['eliminated'])+int(x['new_errors'])
            by[k][x['form']]=v
            for tag in [x['level'],x['object'],'all']:
                vals[tag+'-'+x['form']].append(v)
                if x['form']!='blind':vals[tag+'-strict'].append(v)
                indicators[name].setdefault(tag+'-'+x['form'],{})[k]=v
        for k,x in by.items():
            if 'paired' not in x:continue
            for tag,forms in [('multi',('paired','local','foreign')),('wordstable',('paired','words')),('equiv',('paired','rewrite'))]:
                y=int(all(x[f] for f in forms))
                for groupname in ['all',k[0],'known' if k[0] in ('fifo','irq','apb','dma','scan','burst') else 'transfer']:
                    vals[groupname+'-'+tag].append(y)
                    indicators[name].setdefault(groupname+'-'+tag,{})[k]=y
        runs[name]={k:[sum(v),len(v)]for k,v in vals.items()}
        runs[name]['behavior']={k:sum(int(x[k]or 0)for x in rows if x['form']!='blind' and x['reward'])
            for k in ('errors','total','boundary','boundary_errors','new_errors','eliminated','original')}
        runs[name]['invalid']=sum(not x['reward']for x in rows)
    for name,rows in group(read(root,'pairs'),'run').items():
        for x in rows:
            k=x['object'],x['group']
            assert x['first_only']=='0' and int(x['both'])+int(x['swapped'])<=1
            v=int(x['both'])
            for tag in ('all',x['level'],x['object']):
                f=x['form']
                field=tag+'-both-'+f
                indicators[name].setdefault(field,{})[k]=v
                for col in ['both','swapped','same_text','same_valid']:
                    entry=runs[name].setdefault(tag+'-'+col+'-'+f,[0,0])
                    entry[0]+=int(x[col]);entry[1]+=1
                if x['matched']=='1':
                    entry=runs[name].setdefault(tag+'-matched',[0,0]);entry[0]+=v;entry[1]+=1
                    indicators[name].setdefault(tag+'-matched',{})[k]=v
    diagnosis={}
    for name,rows in group(read(root,'diagnosis'),'run').items():
        diagnosis[name]={}
        for mode,g in group(rows,'mode').items():
            assert len(g)==(144 if 'locked'in name else 48)
            a={k:sum(float(x[k])for x in g)for k in ('inputs','generated','seconds','calls','strict','informative','joint')}
            assert a['generated']==len(g)*(1 if mode=='single'else 2)
            n=0
            for x,y in zip(g[::2],g[1::2]):
                assert x['id'][:-1]==y['id'][:-1]
                n+=int(x['strict']==y['strict']=='1')
            a.update(n=len(g),both=n)
            diagnosis[name][mode]=a
            for key in ('strict','joint','informative'):
                indicators[name][mode+'-'+key]={(x['object'],x['id']):int(x[key])for x in g}
            for tag,v in group(g,'level').items():
                a[tag]=[sum(int(x['strict']) for x in v),len(v)]
    comparisons={}
    def compare(prefix,a,b,fields):
        for field in fields:
            seq=[]
            for arm in [a,b]:
                pool={}
                for seed in (21,22,23):
                    name=prefix+arm+str(seed)
                    if name not in indicators:return
                    for key,value in indicators[name][field].items():pool[key+(seed,)]=value
                seq.append(pool)
            comparisons[prefix+a+'-to-'+b+'-'+field]=paired(*seq)
    for a,b in [('local','pair'),('common','pair'),('mixed','pair'),('pair','hybrid'),('dup','hybrid'),
                ('null','hybrid'),('repeat','pair'),('half','pair'),('pair','blend'),('pair','long'),
                ('t1-neutral-','long'),('pair','chosen'),('pair','dpo'),('chosen','dpo'),('dpo','mined'),
                ('pair','strict'),('pair','dense'),('strict','dense'),('chosen','strict')]:
        for stage in ['dev-','locked-']:
            compare(stage,a,b,['all-both-paired','all-matched','all-multi','all-local','all-equiv','all-wordstable']+
                    (['transfer-both-paired','transfer-multi','native-native']if stage=='locked-'else []))
    for a,b in [('pair','lab-terminal'),('lab-teacher','lab-balanced'),('lab-balanced','lab-warm'),('lab-silent','lab-terminal'),('lab-terminal','lab-evidence'),
                ('lab-terminal','lab-test'),('lab-teacher','lab-dpo'),('lab-teacher','lab-terminal')]:
        compare('lab-locked-',a,b,['real-strict','real-joint','real-informative'])
    numeric={}
    for name,rows in group(read(root,'updates'),'run').items():
        valid=[x for x in rows if x['grad_l2']]
        assert len(valid)==int(jobs[name]['steps'])==sum(float(x['delta_l2'])>0 for x in rows)
        assert len({x['after']for x in valid})==len(valid)
        numeric[name]=dict(updates=len(valid),groups=len(rows),
            clipped=sum(float(x['grad_l2'])>float(x['clipped_l2'])+1e-5 for x in valid),
            grad=stats([float(x['grad_l2'])for x in valid]),delta=stats([float(x['delta_l2'])for x in valid]))
    for name,rows in group(read(root,'samples'),'run').items():
        assert len(rows)==4*numeric[name]['groups']
        numeric[name]['rewards']=dict(Counter(x['reward']or 'invalid'for x in rows))
        numeric[name]['drift']={k:stats([abs(float(x[k])) for x in rows if x[k]]) for k in ('mean_abs','max_abs','padding','unpadded')}
        numeric[name]['objective_gap']=stats([abs(sum((float(x['old'])-float(x['new']))*float(x['adv'])for x in g)/4)
            for g in group(rows,'i').values()])
    for name,rows in group(read(root,'margins'),'run').items():
        for key,g in group(rows,'split').items():
            numeric[name][key]=dict(n=len(g),wins=sum(float(x['margin'])>0 for x in g),
                ref=sum(float(x['ref'])>0 for x in g),end=sum(float(x['final'])>0 for x in g),
                length={k:[sum(float(x['margin'])>0 for x in v),len(v)] for k,v in
                    group([dict(x,relation='short' if int(x['chosen'])<int(x['rejected'])else 'long' if int(x['chosen'])>int(x['rejected'])else 'equal')for x in g],'relation').items()})
    for name,rows in group(read(root,'episodes'),'run').items():
        numeric[name]['episodes']={k:sum(float(x[k])for x in rows) for k in ('strict','score','joint','informative')}
    return dict(totals=totals,budgets=budgets(formal),runs=runs,diagnosis=diagnosis,comparisons=comparisons,numeric=numeric)

if __name__=='__main__':
    s=summarize(Path(sys.argv[1]))
    with open(sys.argv[2],'x') as f:json.dump(s,f,indent=1,sort_keys=True)
    print({k:v['n']for k,v in s['totals'].items()},len(s['comparisons']))

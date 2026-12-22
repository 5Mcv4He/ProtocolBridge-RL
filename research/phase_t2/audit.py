"""Independent numerical/engineering replay. Only flat numeric summaries leave local storage."""
import json,math,sys,csv,statistics as st
from collections import Counter,defaultdict
from pathlib import Path
from .queue import read,sha,write
from .panel import load,grade,emulate,oracle
from .evaluate import measures
from .lab import adjudicate,query,bonus
from .rubric import prefer
from research.phase_t1.native import assess

def check_preferences(root,tools):
    d=root/'preferences'
    meta=read(d/'receipt.json')
    counts=Counter()
    for name,h in meta['hashes'].items():
        assert h==sha(d/name)
        for x in load(d/name):
            assert x['prompt']==x['task']['prompt']
            a,b=[grade(x['task'],x[k],tools/'icarus')for k in ['chosen','rejected']]
            assert prefer(a,b)==(1,x['reason'])
            counts[name,x['reason']]+=1
    return [dict(file=k,reason=r,n=n)for (k,r),n in counts.items()]

def replay_case(t,c,tools):
    v=(assess if t['form']=='native' else grade)(t,c['output'],tools/'icarus')
    for key in ('reward','errors','boundary_errors','new_errors','eliminated','executable'):
        assert v.get(key)==c.get(key)
    if c['executable']and c['form']!='native':
        assert c['function']==''.join(map(str,map(int,emulate(t['object'],c['output']))))

def extract(name,tasks,results):
    grouped=defaultdict(dict)
    for i,(t,x) in enumerate(zip(tasks,results,strict=True)):
        assert t['form']==x['form']and x['contract']==t['contract']
        grouped[t['group'],t['form']][t['side']]=(t,x)
        yield dict(run=name,i=i,level=x['level'],object=t['object'],contract=t['contract'],form=t['form'],
              side=t['side'],group=t['group'],edit=x['edit'],old=x['cost'],length=x['length'],
              **{k:x.get(k)for k in ('delivered','syntax','compiled','executable','reward','errors','total',
                                    'boundary','boundary_errors','new_errors','eliminated','original')})
    for (group,f),pair in grouped.items():
        if f=='native':continue
        (a,x),(b,y)=pair[0],pair[1]
        def test(task,case):
            return case.get('function')==''.join(map(str,map(int,oracle(task['object'],task['index']))))
        assert a['index']!=b['index']
        if f!='local':assert a['initial']==b['initial']
        if f=='blind':assert a['prompt']==b['prompt']
        p,q=(test(a,x),test(b,y))
        yield dict(run=name,group=group,level=x['level'],object=a['object'],form=f,
            both=int(p and q),swapped=int(test(a,y) and test(b,x)),
            first_only=int(p and test(b,x)),same_text=int(x['output']==y['output']),
            same_valid=int(x['executable'] and x.get('function')==y.get('function')),
            matched=int(bool(f=='paired' and abs(x['edit']-y['edit'])<=2 and abs(x['cost']-y['cost'])<=8)))

def audit_steps(root,tools,j,d,tables):
    name=j['name'];r=read(d/'result.json')
    steps=load(d/'steps.jsonl')
    kind=j['module']
    if kind=='fit':
        assert sum(x['tokens']for x in steps)==r['tokens'] and sum(x['answers']for x in steps)==r['answers']
        assert all(x['delta_l2']>0 and x['grad_l2']>0 for x in steps)
        assert read(d/'step-0000/state.json')['adapters']!=read(d/f"step-{r['steps']:04}/state.json")['adapters']
        for i in range(0,len(steps),16):
            g=steps[i:i+16]
            tables['curves'].append(dict(run=name,offset=i,n=len(g),**{k:st.mean(x[k]for x in g)for k in ('loss','grad_l2','delta_l2')}))
        return
    assert r['log']==sha(d/'steps.jsonl')
    policy=r['before']
    changes=0
    if kind=='learn':
        train=load(root/'v2/paired.jsonl')
        if 'pairs'in r:
            ref=read(d/'reference.json')
            assert ref['source']==policy
            for i,g in enumerate(load(d/'margins.jsonl')):
                assert g['before']==ref['values'][i]
                a,b=g['after'];c,e=g['before']
                assert math.isclose(g['margin'],a-b-c+e,abs_tol=1e-6)
                tables['margins'].append(dict(run=name,i=i,split=g['split'],chosen=g['lengths'][0],rejected=g['lengths'][1],
                    ref=c-e,final=a-b,margin=g['margin']))
            if j['method']!='chosen':assert abs(steps[0]['loss']-math.log(2))<1e-5
    else:train=load(root/'lab-train.jsonl')
    for i,x in enumerate(steps):
        assert x.get('before',policy)==policy
        if x['delta_l2']>0:
            changes+=1
            assert x['grad_l2']>0 and x['after']!=policy
            assert math.isclose(min(j.get('clip',4),x['grad_l2']),x['clipped_l2'],abs_tol=1e-5)
        else:assert x['after']==policy
        assert x['step']==changes
        policy=x['after']
        tables['updates'].append(dict(run=name,i=i,**{k:x.get(k)for k in ('step','loss','gradient','grad_l2','clipped_l2','delta_l2','after')}))
        if 'values' not in x:continue
        t=train[x['position']]
        adv=x.get('advantages',x.get('adv'))
        for k,y in enumerate(x['values']):
            assert abs(adv[k]-(y-st.mean(x['values'])*4/3+y/3))<1e-6
            if kind=='agent':
                v=query(t,x['first'][k],tools/'icarus')
                assert v==x['obs'][k]
                z=adjudicate(t,v,x['second'][k])
                assert z==x['judgments'][k] and bonus(z,j['method'])==y
                assert x['mask'][k]==[len(x['p'])-1,len(x['q'][k])-1]
                tables['episodes'].append(dict(run=name,i=i,k=k,object=t['object'],score=y,adv=adv[k],
                    first_logp=x['logp'][0][k],second_logp=x['logp'][1][k],**z))
            else:
                c=x['candidates'][k]
                v=grade(t,c['output'],tools/'icarus')
                assert v['reward']==c['reward'] and v['errors']==c['errors']
                val=float(v['reward'] or 0)
                if j['method']=='dense' and v['executable']:
                    val=.5*val+.5-.25*(v['errors']/v['total']+v['boundary_errors']/v['boundary'])
                assert abs(y-val)<1e-6
                err=[b-a for a,b in zip(c['behavior'],c['train_logp'],strict=True)]
                assert abs(st.mean(err))<.08
                single=c.get('single_logp')
                tables['samples'].append(dict(run=name,i=i,k=k,object=t['object'],n=len(err),reward=c['reward'],
                   value=y,adv=adv[k],old=st.mean(c['behavior']),new=st.mean(c['train_logp']),
                   max_abs=max(map(abs,err)),mean_abs=st.mean(map(abs,err)),
                   unpadded=st.mean(abs(a-b)for a,b in zip(single,c['behavior'])) if single else None,
                   padding=st.mean(abs(a-b)for a,b in zip(single,c['train_logp'])) if single else None))
        if 'loss'in x:
            if kind=='learn':
                obj=sum(a*b for a,b in zip(adv,x['nll']))/4
            else:obj=-sum(a*(u+v)for a,u,v in zip(adv,*x['logp']))/4
            assert abs(obj-x['loss'])<1e-5
    assert changes==r['steps'] and policy==r['end']

def export(root,tools,dest):
    tables=defaultdict(list)
    tables['preferences']=check_preferences(root,tools)
    for f in sorted((root/'runs').glob('*/done.json')):
        j=read(f)['job'];name=j['name'];kind=j['module']
        d=f.parent/'model';g=read(f.parent/'guard.json')
        assert g['exit_code']==0 and not g['guard_stop'] and sha(d/'result.json')==read(f)['result']
        r=read(d/'result.json')
        tables['jobs'].append(dict(name=name,plan=read(f)['plan'],kind=kind,size=j['size'],seed=j.get('seed'),
           method=j.get('method',Path(j.get('arm','')).name),lr=j.get('lr',.0002 if kind=='fit' else None),source=j.get('source'),
           result=sha(d/'result.json'),wall=g['seconds'],rss=g['peak_rss'],swap=g['peak_swap_growth'],available=g['min_available'],
           pressure_in=g['before']['kernel_pressure'],pressure_out=g['after']['kernel_pressure'],response=g['peak_response_seconds'],
           **{k:r.get(k) for k in ('peak','steps','start','end','tokens','answers','samples','generated','prompt_tokens','generation','verification','episodes','seconds','ref_seconds','ref_tokens','policy')}))
        if kind=='evaluate':
            tasks=load(root/('v2/'+j['panel']+'.jsonl'))
            if j.get('native'):tasks+=load(root/'native.jsonl')
            cases=load(d/'cases.jsonl')
            assert sha(d/'cases.jsonl')==r['cases'] and measures(cases)==r['metrics']
            for t,c in zip(tasks,cases,strict=True):replay_case(t,c,tools)
            for x in extract(name,tasks,cases):tables['pairs' if 'both'in x else 'cases'].append(x)
        elif kind=='agent' and j['panel']!='train':
            tasks={t['id']:t for t in load(root/('lab-'+j['panel']+'.jsonl'))}
            assert sha(d/'cases.jsonl')==r['cases']
            for x in load(d/'cases.jsonl'):
                t=tasks[x['id']]
                if x['calls']:assert x['actual']==query(t,x['first'],tools/'icarus')
                z=adjudicate(t,x['actual'],x['second'])
                assert all(x[k]==v for k,v in z.items())
                tables['diagnosis'].append(dict(run=name,**{k:x[k] for k in ('bound','calls','fresh','generated','id','informative','inputs','joint',
                      'level','mode','object','process','seconds','strict','submitted','supported')}))
        else:audit_steps(root,tools,j,d,tables)
    dest.mkdir()
    for name,rows in tables.items():
        with (dest/(name+'.csv')).open('x')as fp:
            w=csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator='\n')
            w.writeheader();w.writerows(rows)
    print({k:len(v) for k,v in tables.items()})

if __name__=='__main__':export(*map(Path,sys.argv[1:]))

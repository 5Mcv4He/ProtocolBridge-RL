"""Recheck shift probes, policy identities and local reward traces before public release."""
from collections import Counter
from pathlib import Path
import sys,csv,statistics as st
from .panel import grade,load,save,read
from .queue import write,sha
from .lab import query,adjudicate
from .shift import cases,normalize

def table(dest,name,rows):
    with (dest/(name+'.csv')).open('x')as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)

def export(root,tools,dest):
    probes=[];states=[];drift=[]
    for f in sorted((root/'shift').glob('*/model/result.json')):
        result=read(f);d=f.parent
        assert result['cases']==sha(d/'cases.jsonl')
        for i,((x,mode,prompt,m),y)in enumerate(zip(cases(root),load(d/'cases.jsonl'),strict=True)):
            assert prompt==y['prompt'] and mode==y['mode']
            v=grade(x,normalize(y['output'],mode,m),tools/'icarus')
            assert v['reward']==y['reward']
            probes.append(dict(source=result['source'],i=i,mode=mode,contract=x['contract'],reward=y['reward'],
                               length=y['length'],elapsed=result['seconds'],peak=result['peak']))
    table(dest,'language',probes)
    originals=load(root/'preferences/train.jsonl')
    mined=load(root/'mined/train.jsonl')
    changed=[]
    for i,(a,b)in enumerate(zip(originals,mined,strict=True)):
        if a==b:continue
        assert a['chosen']==b['chosen'] and a['prompt']==b['prompt'] and i%2==0
        v=grade(b['task'],b['rejected'],tools/'icarus')
        assert v['reward']==0
        changed.append(dict(i=i,object=b['task']['object'],contract=b['task']['contract'],policy=b['negative_policy'],
                       errors=v['errors'],new=v['new_errors'],boundary=v['boundary_errors']))
    table(dest,'substitutions',changed)
    controls=read(root/'v2/manifest.json')
    assert all(sha(root/'v2'/k)==v for k,v in controls.items())
    from transformers import AutoTokenizer
    from research.phase_t1.fit import encode_row
    tok=AutoTokenizer.from_pretrained(tools/'models/qwen-coder-15-q4',local_files_only=True)
    seen_inputs=set()
    seen_labels=set()
    costs=[]
    for split in ('train','dev','valid','locked'):
        inputs=set()
        labels=set()
        for i,x in enumerate(load(root/'v2'/(split+'.jsonl'))):
            ids,cut=encode_row(tok,x)
            inputs.add(tuple(ids[:cut]))
            labels.add(tuple(ids[cut:]))
            costs.append(dict(split=split,i=i,object=x['object'],contract=x['contract'],group=x['group'],
                              side=x['side'],form=x['form'],edit=x['edit'],errors=x['errors'],characters=len(x['initial']),
                              context=cut,labels=len(ids)-cut))
        assert not (inputs & seen_inputs or labels & seen_labels)
        seen_inputs.update(inputs)
        seen_labels.update(labels)
    table(dest,'costs',costs)
    lab=load(root/'lab-train.jsonl')
    for f in sorted((root/'runs').glob('*/done.json')):
        d=f.parent/'model';j=read(f)['job'];r=read(d/'result.json')
        name=j['name']
        if j['module']=='fit':
            end=d/('step-%04d'%j['step'])
            cfg=read(d/'config.json')
            assert cfg['training']==sha(root/'v2'/(j['arm']+'.jsonl'))
            assert r['steps']==j['step']
            params=sha(d/'step-0000/adapters.safetensors')
        elif j['module']=='learn' or j.get('panel')=='train':
            end=d/'final'
            params=r['start']
            steps=load(d/'steps.jsonl')
            if j['module']=='agent':
                for row in steps:
                    i=row['position']
                    if 'values'in row:
                        for k,o in enumerate(row['obs']):
                            assert row['visible'][k]==('?' if j['method']=='silent' else o['value'])
                    elif j['method']=='balanced':
                        assert all(o==query(lab[i+k],row['first'],tools/'icarus')for k,o in enumerate(row['obs']))
                        assert row['second']==[0,1] and row['obs'][0]['value']!=row['obs'][1]['value']
                    else:
                        assert adjudicate(lab[i],row['obs'],row['second'])['joint']
            if 'samples'in r and j['module']=='learn':
                errs=[];cached=[];unpadded=[];mask_change=Counter()
                for row in steps:
                    g=row['candidates']
                    valid=sum(v['reward']is not None for v in g)
                    mask_change[valid]+=1
                    for v in g:
                        errs.extend(map(abs,v['delta']))
                        if 'single_logp'in v:
                            cached.extend(abs(a-b)for a,b in zip(v['single_logp'],v['behavior'],strict=True))
                            unpadded.extend(abs(a-b)for a,b in zip(v['single_logp'],v['train_logp'],strict=True))
                errs.sort()
                drift.append(dict(name=name,tokens=len(errs),mean=st.mean(errs),maximum=errs[-1],p99=errs[int(.99*len(errs))],
                              subset=len(cached),no_batch=st.mean(cached),batch_effect=st.mean(unpadded),
                              **{'valid'+str(k):mask_change[k]for k in range(5)}))
        else:continue
        state=read(end/'state.json')
        assert sha(end/'adapters.safetensors')==state['adapters'] and sha(end/'optimizer.safetensors')==state['optimizer']
        states.append(dict(name=name,initial_sha256=params,final=state['adapters'],optimizer=state['optimizer'],
            step=state['step'],validation=state.get('valid'),log=sha(d/'steps.jsonl'),order=sha(d/'order.json') if j['module']=='fit' else None))
    by={x['name']:x['final']for x in states}
    for f in (root/'runs').glob('*/done.json'):
        j=read(f)['job'];r=read(f.parent/'model/result.json')
        if j.get('source') in by:
            assert r.get('policy',r.get('start'))==by[j['source']]
    table(dest,'states',states);table(dest,'drift',drift)
    locked=read(root/'plans/sealed.json')['jobs']
    deliveries=[]
    for j in locked:
        prefix='lab-' if j['module']=='agent' else ''
        proof=read(root/(prefix+'opened-'+j['source']+'.json'))
        assert proof['policy']==j['policy'] and proof['data']==(j['data']if prefix else controls['locked.jsonl'])
        deliveries.append(dict(name=j['name'],**proof))
    assert len(deliveries)==len(list(root.glob('*opened-*.json')))
    table(dest,'openings',deliveries)
    events=[]
    for f in sorted((root/'interruptions').glob('*/audit.json')):
        a=read(f)
        j=next(j for j in locked if j['name']==a['job'])
        guard=f.parent/'attempt/guard.json'
        assert a['guard']==sha(guard) and a['plan']==sha(root/'plans/sealed.json')
        assert a['outputs']==0 and not list((f.parent/'attempt/model').glob('*'))
        assert a['receipt']==sha(f.parent/('lab-opened-'+j['source']+'.json'))
        assert a['policy']==j['policy'] and a['data']==j['data']
        assert a['reason']==read(guard)['guard_stop']=='sustained_memory_or_response_pressure'
        events.append({k:a[k] for k in ('job','plan','policy','data','receipt','guard','outputs','seconds','reason')})
    if events:table(dest,'interruptions',events)
    models={}
    for name in ('pilot05','pair21'):
        cfg=read(root/'runs'/name/'model/config.json')
        models[name]={k:cfg[k]for k in ('model','parameters','trainable','lora','max_length','types')}
    write(dest/'identities.json',dict(v2=controls,models=models,native=sha(root/'native.jsonl'),lab=read(root/'lab.json'),
            prefs=read(root/'preferences/receipt.json'),mined=sha(root/'mined/receipt.json'),seal=sha(root/'plans/sealed.json')))
    print('verified',len(probes),len(changed),len(states),len(deliveries))

if __name__=='__main__':export(*map(Path,sys.argv[1:]))

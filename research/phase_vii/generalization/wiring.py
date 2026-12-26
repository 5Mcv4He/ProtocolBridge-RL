"""Active-level counterfactuals on existing real controllers. Return full RTL."""
from collections import Counter
from pathlib import Path
import re
import sys
from . import assembly,contracts,rebuild,probes,repeat_edges as edge
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write

PINS=dict(sampled_receiver='start',page_ingress='first',window_watchdog='mask',qualified_edge='enable',
          stereo_mailbox='clear',display_monitor='valid',axil_to_apb4_queue_003='arvalid',
          burst_audit='req',queue='push',router_ownership='grant',token_fanout='put',packet_merge='allow',
          spmi='valid',lin_service='valid',uart_spool='tick',bus_controller='allow',swd='park',
          finite_ahb_apb_v1='hreq',axil_to_apb4_decoupled_004='bready',axil_to_apb4_router_002='bready')


def invert(text,signal):
    head,body=text.split(';',1)
    body,n=re.subn(r'(!?)\b'+signal+r'\b',lambda m:signal if m[1] else '!'+signal,body)
    require(n==1,'Ambiguous wiring '+signal)
    return head+';'+body


def message(src,name,active):
    return (src+'\nBoard wiring change. The pin '+name+' must be active '+('HIGH' if active else 'LOW')+
            '. HIGH means an assertion is a 1 on the pin. LOW means an assertion is a 0. '
            'Check its polarity at the point of use, changing it only if necessary. '
            'Leave other functionality unchanged. Return the entire module.')


def panels(m,c,name):
    g=contracts.verifier(m,c)
    iw=sum(w for w,n in c.inputs)
    ow=sum(w for w,n in c.outputs)
    require((1,name) in c.inputs and not c.observer,'Not a device input')
    idx=0
    for w,n in c.inputs:
        if n==name:
            break
        idx+=w
    for role in ('terminal','heldout','repeat'):
        rows=edge.repeated(m,c)[1] if role=='repeat' else g.steps.material(c,role)[1].splitlines()
        require(all(len(r)==iw+ow and set(r)<={'0','1'} for r in rows),'Unaligned pin trace')
        low=[r[:idx]+str(1-int(r[idx]))+r[idx+1:] for r in rows]
        yield role,(rows,low),ow


def grade_one(c,text,pairs):
    result={}
    for role,stimuli,ow in pairs:
        # Each panel begins with synchronous reset. Reinitialize for each polarity.
        count=[]
        for vector in stimuli:
            trace,_=probes.observe(c,text,vector)
            count.append(sum(actual!=row[-ow:] for actual,row in zip(trace,vector,strict=True)))
        result[role]=count
    return result


def dataset(validate=False):
    train={'copy':[],'toggle':[],'paired':[]}
    test=[]
    starts={}
    control=[]
    index=0
    for part,m,obj,c,s in assembly.labels():
        high=s.strip()
        pin_name=PINS[obj]
        low=invert(high,pin_name)
        require(high==invert(low,pin_name),'Not reversible')
        files=[high,low]
        if validate:
            g=contracts.verifier(m,c)
            pairs=list(panels(m,c,pin_name))
            stats=[]
            for i,src in enumerate(files):
                res=rebuild.diagnostic(g,src)
                require(all(r['category']==('pass','transition_mismatch')[i] for r in res),
                        'Unobservable inversion '+c.name)
                counts=grade_one(c,src,pairs)
                require(all(v[i]==0 and v[1-i]>0 for v in counts.values()),'Bad vector '+c.name)
                stats.append(dict(code=pin(src),errors=counts))
            control.append(dict(task=c.name,files=stats))
        if part=='fit':
            for arm,rows in train.items():
                for desired in (0,1):
                    selected={'copy':desired,'toggle':1-desired,'paired':index%2}[arm]
                    rows.append(dict(prompt=message(files[selected],pin_name,not desired),answer=files[desired]))
            index+=1
        else:
            for start in (0,1):
                for desired in (0,1):
                    key=f'{c.name}/{start}/{desired}'
                    starts[key]=(m,c,files[start],files[desired],pin_name)
                    test.append(dict(id=key,object=obj,start=start,desired=desired,
                                prompt=message(files[start],pin_name,not desired)))
    require(len(test)==48 and index==40,'Object drift')
    return train,dict(test=test),starts,control


def grade(answers):
    _,test,starts,_=dataset()
    cache={}
    cases={}
    rows=[]
    for t,y in zip(test['test'],answers,strict=True):
        key=t['id']
        require(key==y['id'],'Wrong generation')
        m,c,initial,target,name=starts[key]
        text=y['text'].strip()
        signature=(c.name,pin(text))
        if signature not in cache:
            if c.name not in cases:
                cases[c.name]=list(panels(m,c,name))
            scores=rebuild.diagnostic(contracts.verifier(m,c),text)
            result=dict(legacy=[v['category'] for v in scores])
            if all(s['category'] in ('pass','transition_mismatch') for s in scores):
                try:
                    result['errors']=grade_one(c,text,cases[c.name])
                except ValueError as exc:
                    if str(exc) not in ('Compilation error','Missing cycles'):
                        raise
                    result['unresolved']=True
            cache[signature]=result
        result=cache[signature]
        ok='errors' in result and all(v[t['desired']]==0 for v in result['errors'].values())
        require(text!=target or ok,'True source rejected')
        rows.append(dict(id=key,source=pin(text),same=initial==text,exact=text==target,passed=ok,**result))
    return dict(rows=rows)


def analysis(runs,control,validate,previous=None):
    from .review import arms,model
    train,test,_,actual=dataset(validate)
    require(not validate or actual==control,'Wiring controls drift')
    if previous:
        adapters={x['run'].replace('rebuild-','transferpin-'):x for x in previous
                  if 'adapter' in x['result']}
        require(len(runs)==4 and set(adapters)=={r['run'] for r in runs},'Missing parent')
    else:
        require(len(runs)==7 and {r['run'] for r in runs}==arms('wiring',train),'Missing trial')
    results={}
    for r in runs:
        v=model(r,{'wiring-fit.json':train,'wiring-test.json':test},'module_fit')
        cfg=v['plan']
        require(cfg['size']=='15' and cfg['lr']==5e-5 and cfg['short_tokens']==cfg['max_tokens']==1280,
                'Wrong setting')
        if previous:
            base=adapters[r['run']]
            require(v['steps']==0 and cfg['start']==base['run'] and cfg['adapter']==base['result']['adapter']
                    and v['weights']==base['result']['weights'],'Refit detected')
        else:
            require('adapter' not in cfg,'Training restart')
        if validate:
            require(grade(v['rows'])==r['grade'],'Wiring replay failed')
        stats=Counter()
        paired={}
        for t,y,g in zip(test['test'],v['rows'],r['grade']['rows'],strict=True):
            require(g['id']==t['id']==y['id'] and g['source']==pin(y['text'].strip()),'Data mismatch')
            stats.update(n=1,passed=g['passed'],exact=g['exact'],copied=g['same'])
            stats['retain' if t['desired']==t['start'] else 'fix']+=g['passed']
            paired.setdefault((t['object'],t['start']),[]).append(g)
        for (obj,start),(a,b) in paired.items():
            stats.update(both=a['passed'] and b['passed'],response_changed=a['source']!=b['source'])
            if not start:
                stats['all_four']+=int(all(s['passed'] for j in (0,1) for s in paired[obj,j]))
        results[r['run']]=stats
    return results


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        train,test,_,controls=dataset(True)
        write(d/'wiring-check.json',controls)
        write(d/'wiring-fit.json',train)
        write(d/'wiring-test.json',test)
        print(len(controls),len(train['paired']),len(test['test']))
    else:
        scores=grade(read(d/'result.json')['rows'])
        write(d/'grade.json',scores)
        print(d.name,Counter(r['id'][-3:] for r in scores['rows'] if r['passed']))

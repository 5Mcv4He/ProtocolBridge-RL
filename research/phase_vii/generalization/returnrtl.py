"""Full RTL delivery transfer from synthetic window controls to multicycle subsystems."""
from collections import Counter
from pathlib import Path
from random import Random
import re
import sys
from . import bounds, whole, interval, contracts, rebuild, pins, repeat_edges as edge
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write


def prompt(draft,desc,gate):
    return (draft.strip()+'\n'+desc+f'\nReview the assignment to {gate}. It may only accept the first '
            'position. If necessary restore the whole range. Change nothing else. Return the entire module.')


def independent(index,width,lo,hi):
    rng=Random(index)
    seq=[]
    expected=[]
    state=0
    for cycle in range(512):
        rst=int(cycle%127==0)
        x=(cycle+3)%(1<<width)
        payload=rng.randint(1,255)
        step=int(cycle<257 or rng.randrange(3)!=0)
        seq.append((rst,x<<9|step<<8|payload))
        if rst:
            state=0
        elif step and x in range(lo,hi+1):
            state=[state+payload,state^payload,payload,state-payload,
                   state|payload,max(state,payload),state+1,state+payload+1][index%8]%256
        expected.append(state)
    return seq,expected


def synthetic(validate=False):
    rng=Random(148)
    excluded={tuple(t['bounds']) for t in interval.train()['mixed']}
    excluded.update((r[4],r[5]) for r in bounds.RULES)
    excluded.update((l,h) for _,l,h in interval.CASES)
    combos=[(l,h) for l in range(40) for h in range(l+1,min(64,l+20)) if (l,h) not in excluded]
    rng.shuffle(combos)
    windows=[(l,h) for l,h in combos if h<16][:16]+[(l,h) for l,h in combos if h>=16][:48]
    rng.shuffle(windows)
    require(len(set(windows))==64,'Not enough distinct gates')
    train={'copy':[],'explicit':[],'mixed':[]}
    controls=[]
    for i,(lo,hi) in enumerate(windows):
        width=hi.bit_length()
        x=rng.choice('cursor step_q index_q phase ptr period cycle sample_no slot_id position tap'.split())
        d=rng.choice('valid enabled active pass_data shift_in keep_bin select_slot fire use_sample enable_q'.split())
        expr=['q + sample','q ^ sample','sample','q - sample','q | sample',
              'q > sample ? q : sample','q + 1', 'q + sample + 1'][i%8]
        line=interval.solution(x,d,lo,hi)
        body=whole.HEADER+f"""
wire [{width-1}:0] {x} = d[{width+8}:9];
wire [7:0] sample = d[7:0];
wire {d};
reg [7:0] q;
{line}
always @(posedge clk) begin
  if (rst) q <= 0;
  else if (d[8] && {d}) q <= {expr};
end
assign y = {{8'd0,q}};
endmodule"""
        damaged=body.replace(line,f'assign {d} = {x} == {lo};')
        for arm,rows in train.items():
            kind='boundary' if arm!='explicit' and i%2 else 'inclusive'
            desc=interval.requirement(x,lo,hi,kind).replace('6-bit',str(width)+'-bit')
            rows.append(dict(prompt=prompt(body if arm=='copy' else damaged,desc,d),answer=body))
        if validate:
            seq,y=independent(i,width,lo,hi)
            good,_=pins.simulate(body,seq)
            bad,_=pins.simulate(damaged,seq)
            require(good==y and bad!=y,'Weak training contrast')
            controls.append(dict(rule=i,correct=pin(body),initial=pin(damaged),behavior=pin(str(y)),
                                 mismatches=sum(u!=v for u,v in zip(y,bad,strict=True))))
    return train,controls


def data():
    tasks=[]
    files={}
    for key,m,c,rule,template in bounds.cases():
        name,_,x,w,lo,hi,cap,note=rule
        for mode in ('clean','inclusive','boundary','implicit'):
            line=interval.solution(x,bounds.D,lo,hi)
            correct=template.replace('@GATE@',line)
            initial=correct if mode=='clean' else template.replace('@GATE@',f'assign {bounds.D} = {x} == {lo};')
            if mode=='implicit':
                desc=c.spec()+f'\n{x} ranges from 0 to {cap} in operation. Set {bounds.D} when '+note+'.'
            else:
                desc=interval.requirement(x,lo,hi,'inclusive' if mode=='clean' else mode).replace('6-bit',str(w)+'-bit')
            idx=key+'/'+mode
            files[idx]=(m,c,initial.strip(),correct.strip())
            tasks.append(dict(id=idx,mode=mode,group=name,starter=pin(initial),
                              prompt=prompt(initial,desc,bounds.D)))
    require(len(tasks)==len(set(r['prompt'] for r in tasks))==56,'Repeated test')
    return dict(test=tasks),files


def judge(m,c,text):
    checks=rebuild.diagnostic(contracts.verifier(m,c),text)
    doc=dict(classes=[v['category'] for v in checks],passed=False)
    if all(v['reward']==1 for v in checks):
        try:
            info=edge.inspect(text,edge.repeated(m,c))
        except ValueError as exc:
            if str(exc) not in ('Missing cycles','Compilation error'):
                raise
            return dict(doc,stress=None)
        return dict(doc,passed=not info['errors'],stress=info)
    return doc


def grade(answers):
    test,files=data()
    rows=[]
    cache={}
    for t,y in zip(test['test'],answers,strict=True):
        require(t['id']==y['id'],'Missing full module')
        m,c,draft,fixed=files[t['id']]
        text=y['text'].strip()
        key=c.name,pin(text)
        if key not in cache:
            cache[key]=judge(m,c,text)
        result=cache[key]
        exact=text==fixed
        flat=rebuild.flat(text)==rebuild.flat(fixed)
        only_gate=False
        if text.count('assign '+bounds.D+' ')==1:
            prefix,sep,tail=text.partition('assign '+bounds.D+' ')
            changed=prefix+'@GATE@'+tail.partition(';')[-1]
            start=re.sub('assign '+bounds.D+' [^;]+;','@GATE@',draft)
            only_gate=changed==start
        require(not exact or result['passed'],'Correct answer rejected')
        rows.append(dict(id=t['id'],source=pin(text),copied=text==draft,exact=exact,
                         flat=flat,only_gate=only_gate,**result))
    return dict(rows=rows)


def analysis(runs,panel,validate):
    from .review import model,arms
    train,original=synthetic(validate)
    test,_=data()
    if validate:
        require(original==panel,'Labels drifted')
    require(len(runs)==7 and {r['run'] for r in runs}==arms('returnrtl',train),'Incomplete study')
    out={}
    for r in runs:
        x=model(r,{'returnrtl-fit.json':train,'returnrtl-test.json':test},'module_fit')
        cfg=x['plan']
        require(cfg['size']=='15' and cfg['lr']==5e-5 and cfg['max_tokens']==cfg['short_tokens']==1280
                and 'adapter' not in cfg,'Changed model')
        if validate:
            require(grade(x['rows'])==r['grade'],'Wrong grade')
        group={}
        for t,y,v in zip(test['test'],x['rows'],r['grade']['rows'],strict=True):
            require(y['id']==v['id']==t['id'] and pin(y['text'].strip())==v['source'],'Changed text')
            b=group.setdefault(t['mode'],Counter())
            b.update(n=1,passed=v['passed'],copied=v['copied'],flat=v['flat'],exact=v['exact'],
                     only_gate=v['only_gate'] and v['passed'],length=y['stop']=='length',
                     legacy=v['classes']==['pass','pass'])
            b[t['group']]+=v['passed']
        out[r['run']]=group
    return out


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        train,checks=synthetic(True)
        test,_=data()
        write(d/'returnrtl-check.json',checks)
        write(d/'returnrtl-fit.json',train)
        write(d/'returnrtl-test.json',test)
        print(len(checks),len(test['test']))
    else:
        results=grade(read(d/'result.json')['rows'])
        write(d/'grade.json',results)
        print(d.name,Counter(v['id'].split('/')[-1] for v in results['rows'] if v['passed']))


def extracted(draft,text):
    """Return only an assignment whose surrounding bytes were preserved."""
    match,=re.finditer(r'\bassign\s+in_region\s*=[^;]*;',draft)
    prefix,suffix=draft[:match.start()],draft[match.end():]
    if not (text.startswith(prefix) and text.endswith(suffix)):
        return None
    line=text[len(prefix):len(text)-len(suffix)]
    return line if re.fullmatch(r'assign\s+in_region\s*=[^;]*;',line) else None


def boundary_review(runs,prior=None):
    _,sources=data()
    cases={k:(c,m,r,s) for k,m,c,r,s in bounds.cases()}
    results=[]
    seen={}
    for run in runs:
        for ans,g in zip(run['result']['rows'],run['grade']['rows'],strict=True):
            if not g['passed']:
                continue
            name=g['id']
            text=ans['text'].strip()
            require(name==ans['id'] and g['source']==pin(text),'Changed passing module')
            line=extracted(sources[name][2],text)
            row=dict(run=run['run'],id=name,source=g['source'],gate=line)
            if line is not None:
                key=name.rsplit('/',1)[0]
                if prior is not None:
                    original=prior[len(results)]
                    require(all(original[k]==v for k,v in row.items()),'Changed gate')
                    row['local']=original['local']
                else:
                    if (key,line) not in seen:
                        seen[key,line]=bounds.value(*cases[key],line)
                    row['local']=seen[key,line]
                require(row['local']['answer']==pin(line),'Wrong range expression')
                if 'source' in row['local']:
                    require(row['local']['source']==pin(cases[key][3].replace('@GATE@',line)),
                            'Wrong reconstructed source')
                    require(cases[key][3].replace('@GATE@',line).strip()==text,'Wrong wrapper')
            results.append(row)
    return results


def boundary_summary(runs,get,validate):
    old=get('returnrtl-ranges.ndjson.gz')
    require(boundary_review(runs,None if validate else old)==old,'Local behavior changed')
    by={}
    for r in old:
        b=by.setdefault(r['run'],{}).setdefault(r['id'].split('/')[-1],Counter())
        checker=r.get('local',{})
        b.update(module_pass=1,surroundings_preserved=r['gate'] is not None,
                 fully_confirmed=checker.get('passed',False),counterexample=checker.get('category')=='local')
    return by

"""Transfer of procedural ownership repair to complete historical model outputs."""
from collections import Counter
from itertools import product
from pathlib import Path
from types import SimpleNamespace
import sys
from . import ownership as own, rebuild, contracts, repeat_edges as edge
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write

ISSUES={'BLKANDNBLK','MULTIDRIVEN','MULTIDRIVENPROC','ALWCOMBORDER'}


def prompt(spec,src,note=''):
    return (spec+'\nReview this implementation. Remove any conflicting procedural drivers, '
        'preserving functionality. If correct, keep it unchanged. Return the entire module.\n'
        +src.strip()+note)


def synthetic(check=False):
    panel=[]
    train={'copy':[],'repair':[]}
    for i,(op,gate,style) in enumerate(product(['&','|','^','+','-','*','>>','<<'],
                                               ['go','!go','go && sel','go || sel'],range(2))):
        reg=['history','count','accum','last_word'][i%4]
        eq=f'a {op} b'
        lhs=reg if style==0 else 'result'
        field='result' if style==0 else reg
        good=f"""module target(input logic clk, rst, go, sel, input logic [3:0] a,b, output logic [3:0] result);
  logic [3:0] {reg};
  always_ff @(posedge clk) begin
    if (rst) {lhs} <= 4'd0;
    else if ({gate}) {lhs} <= {eq if style==0 else reg};
  end
  always_comb begin
    {field} = {"rst ? 4'd0 : "+reg if style==0 else eq};
  end
endmodule"""
        bad=good.replace('always_comb begin',"always_comb begin\n    if (rst) "+reg+" = 4'd0;") if not style else (
            good.replace('if (rst)',"if (rst) "+reg+" <= 4'd0;\n    if (rst)"))
        spec=f'On each rising edge synchronously clear to zero on rst, else update result to low four bits of unsigned {eq} when {gate}, else hold.'
        if not style:
            spec+=' Also mask output to zero immediately during rst.'
        for arm in train:
            train[arm].append(dict(object='sampled_alu',answer=good,
                                   prompt=prompt(spec,bad if arm=='repair' else good)))
        if check:
            from random import Random
            rng=Random(997)
            state=0
            vec=[]
            for j in range(256):
                a,b,go,sel=[rng.randrange(v) for v in (16,16,2,2)]
                rst=int(j%47==0)
                y=0 if rst and not style else state
                vec.append(f'{rst}{go}{sel}{a:04b}{b:04b}'+('xxxx' if j==0 and style else f'{y:04b}'))
                val=[a&b,a|b,a^b,a+b,a-b,a*b,a>>b,a<<b][i//8]
                en=[go,not go,go and sel,go or sel][(i//2)%4]
                state=0 if rst else (val%16 if en else state)
            ports=SimpleNamespace(inputs=[(1,'rst'),(1,'go'),(1,'sel'),(4,'a'),(4,'b')],outputs=[(4,'result')])
            res=edge.inspect(good,(ports,vec,4,0))
            flagged,_=own.tags(bad)
            clean,rc=own.tags(good)
            require('BLKANDNBLK' in flagged and rc=='accepted' and not ISSUES.intersection(clean)
                    and not res['errors'],'Bad synthetic control '+str((i,flagged,clean,rc,res)))
            panel.append(dict(id=i,start=pin(bad),solution=pin(good),behavior=res['behavior']))
    return train,panel


def dataset():
    rows=[]
    sources={}
    for r,m,c,src,fixed,fields in own.examples():
        for mode in ('plain','signal','method','clean'):
            note={'signal':'\nReview drivers of '+', '.join(fields)+'.',
                  'method':'\nUse one owner per variable. Separate stored values from combinational outputs or remove a redundant driver.'}.get(mode,'')
            initial=fixed if mode=='clean' else src
            key=r['trial']+'/'+mode
            rows.append(dict(id=key,object=c.name,group=c.family,mode=mode,prompt=prompt(c.spec(),initial,note)))
            sources[key]=(m,c,initial.strip(),fixed.strip())
    require(len(rows)==len({r['prompt'] for r in rows})==36,'Test identity')
    return dict(test=rows),sources


def grade(answers):
    test,sources=dataset()
    rows=[]
    for t,y in zip(test['test'],answers,strict=True):
        require(t['id']==y['id'],'Output mismatch')
        m,c,initial,fixed=sources[t['id']]
        src=y['text'].strip()
        a,b=rebuild.diagnostic(contracts.verifier(m,c),src)
        info=dict(id=y['id'],source=pin(src),same=src==initial,reference=src==fixed,
                  scores=[a['reward'],b['reward']],category=a['category'])
        if a['reward']==b['reward']==1:
            tags,rc=own.tags(src)
            info.update(tags=tags,lint=rc)
            if rc!='accepted' or ISSUES.intersection(tags):
                info['category']='driver_or_lint'
            else:
                try:
                    info['stress']=edge.inspect(src,edge.repeated(m,c))
                    info['category']='edge_error' if info['stress']['errors'] else 'pass'
                except ValueError as exc:
                    if str(exc) not in ('Missing cycles','Compilation error'):
                        raise
                    info['category']='inconclusive'
        elif a['category']!=b['category']:
            info['category']='disagreement'
        require(not info['reference'] or info['category']=='pass','Rejected control')
        require(not info['same'] or (t['mode']=='clean')==(info['category']=='pass'),'Wrong copy grade')
        rows.append(info)
    return dict(rows=rows)


def analysis(runs,control,validate):
    from .review import model,arms
    train,panel=synthetic(validate)
    test,_=dataset()
    require(len(control)==64 and (not validate or panel==control),'Training controls')
    require(len(runs)==5 and {r['run'] for r in runs}==arms('driver',train),'Incomplete cohort')
    out={}
    for run in runs:
        x=model(run,{'driver-fit.json':train,'driver-test.json':test},'module_fit')
        cfg=x['plan']
        require(cfg['size']=='15' and cfg['lr']==5e-5 and cfg['max_tokens']==cfg['short_tokens']==1280
                and 'adapter' not in cfg,'Training mismatch')
        if validate:
            require(grade(x['rows'])==run['grade'],'Driver replay drift')
        by={}
        for t,y,r in zip(test['test'],x['rows'],run['grade']['rows'],strict=True):
            require(y['id']==r['id']==t['id'] and pin(y['text'].strip())==r['source'],'Candidate mismatch')
            stats=by.setdefault(t['mode'],Counter())
            stats.update(n=1,success=r['category']=='pass',copied=r['same'],matches=r['reference'],
                         legacy=r['scores']==[1,1],generated=y['tokens'])
            stats['grade_'+r['category']]+=1
        out[run['run']]=by
    return out


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        train,panel=synthetic(True)
        test,_=dataset()
        write(d/'driver-check.json',panel)
        write(d/'driver-fit.json',train)
        write(d/'driver-test.json',test)
        print(len(panel),len(test['test']))
    else:
        results=grade(read(d/'result.json')['rows'])
        write(d/'grade.json',results)
        print(d.name,Counter(r['category'] for r in results['rows']))

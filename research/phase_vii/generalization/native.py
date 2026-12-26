"""Recover native predicates from archived submissions and vary the repair site."""
from collections import Counter
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import read,write
from . import pins,whole,interval,returnrtl,literals
from .holdout import REPORT

# First shortest successful .sv with a decimal lower/upper conjunction per archive
# family, one site per file. These labels do not imply independent sources.
SITES=[
    ('monitor', 'experiments/phase-iv6/serial-panel/events46-repeat-2/records.jsonl', 5, '9cdf786240e62cb76d85757a888a69ca111b478e1ee4695c50284c8b9e22dce5', 'pos >= 2 && pos <= 37', 6),
    ('window_watchdog', 'experiments/phase-v/formal/vstd-3-from024/records.jsonl', 4, '7bbf29bade477d75329d471ef69b1a31c5954ed7f82e25aee8490af3391e9d7f', 'age >= 2 && age <= 4', 3),
    ('radio', 'experiments/phase-iv6/serial-panel/events46-repeat-2/records.jsonl', 1, '08e509485725326752c3ce388e8e2b2c8965b767a09c6afed8c9e0bc7218129f', "(pos >= 4'd1) && (pos <= 4'd10)", 4),
    ('page_acyclic', 'experiments/phase-iv5/repeat.jsonl', 141, 'e51eb2a81d6c1b0557d20a50496d5415ed1c7590c89a7a4697487db11a25f4a9', 'idx>=80 && idx<=83', 8),
    ('page_ingress', 'experiments/phase-iv/page-budget.jsonl', 41, '5f91e56d7a07e677d07951b04f317e49332a66a38cf2bc637d53dbc8849d6da4', 'idx>=80 && idx<=83', 8),
    ('flash', 'experiments/phase-iv6/continuation/extend46-01/records.jsonl', 3, 'c4151a0645073724dfd528eddd777e4803bf2225461528ed4236893b903ceadd', "(idx >= 8'd80) && (idx <= 8'd83)", 8),
    ('swd', 'experiments/phase-v/capture/sessions/history-collector-v1-w2-10/records.jsonl', 5, '3e9823ef1736d013838281722110f424bc24ea8ace59ff3c3bd19e52481cda38', 'offset>=2 && offset<=4', 6),
    ('uart', 'experiments/phase-v/capture/sessions/history-capture-v1-w1-02/records.jsonl', 3, 'aecbdd61b05b0d57434298c03e5f10eeb7cd01dcd875510d6a739074acf0aebf', "(phase >= 6'd7) && (phase <= 6'd35)", 6),
    ('read', 'experiments/cross-model-v1/paired-study/training/qwen-c75879712647713335fa-01.json', 1, 'c9f62c949f696cf0875d50483955ad14672077060cc5e40e53c95248f9aaf068', "phase >= 7'd4 && phase <= 7'd35", 7),
]
GROUPS={'monitor':'swd','read':'swd','page_acyclic':'flash','page_ingress':'flash'}
MARK='@PREDICATE@'


def examples():
    for name,path,num,sha,old,width in SITES:
        loc=REPORT.parents[2]/path
        with loc.open() as f:
            row=json.load(f) if loc.suffix=='.json' else json.loads(next(s for i,s in enumerate(f,1) if i==num))
        body=row['submission']
        require(pin(body)==sha and row['terminal']['reward']==1,'Parent changed')
        src=body.strip()
        x=re.search(r'[a-zA-Z_]\w*',old)[0]
        lo,hi=map(int,re.findall(r'(?:>=|<=)\s*(?:\d+\x27d)?(\d+)',old))
        decl=re.search(r'\b(?:logic|reg)\s*\['+str(width-1)+r':0\]\s*'+x+r'\b[^;]*;',src)
        require(decl and src.count(old)==1 and 'in_region' not in src,'Unexpected range')
        prefix=src[:decl.end()]
        native=src.replace(old,'('+MARK+')')
        lifted=(prefix+'\nwire in_region;\nassign in_region = '+MARK+';'
                +src[decl.end():].replace(old,'in_region'))
        yield name,x,width,lo,hi,src,old,native,lifted


def request(src,x,lo,where,desc):
    if where=='lifted':
        return returnrtl.prompt(src,desc,'in_region')
    return (src+'\n'+desc+f'\nReview the parenthesized test ({x} == '+str(lo)
            +'). It may only accept the first position. If necessary restore the whole range. '
             'Change nothing else. Return the entire module.')


def tasks():
    for name,x,width,lo,hi,_,old,native,lifted in examples():
        for site,template in [('native',native),('lifted',lifted)]:
            draft=template.replace(MARK,f'{x} == {lo}')
            for mode in ('inclusive','boundary'):
                desc=interval.requirement(x,lo,hi,mode).replace('6-bit',str(width)+'-bit')
                yield dict(id='/'.join((name,site,mode)),prompt=request(draft,x,lo,site,desc),
                           group=GROUPS.get(name,name),starter=pin(draft)),(template,x,width,lo,hi)


def data():
    test=[row for row,_ in tasks()]
    require(len({r['prompt'] for r in test})==len(test)==36,'Ambiguous input')
    return dict(test=test)


@lru_cache(None)
def compiles(src):
    iv=Path(os.environ['IV']).resolve()
    with TemporaryDirectory() as td:
        Path(td,'dut.sv').write_text(src)
        code,log,_=pins.command([iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-tnull','dut.sv'],
                                dict(PATH=os.defpath,TMPDIR=td),td,15)
        if code and 'error' not in log.lower() and 'syntax' not in log.lower():
            raise ValueError('Inconclusive compilation')
        return code==0


@lru_cache(None)
def values(x,width,expr):
    line='assign in_region = '+expr+';'
    if not literals.accept(line,x,'in_region'):
        return
    body=(whole.HEADER+f'\nwire [{width-1}:0] {x}=d[{width-1}:0];\nwire in_region;\n'+line+
          '\nassign y=in_region;\nendmodule')
    try:
        return pins.simulate(body,[(0,i) for i in range(1<<width)])[0]
    except ValueError as exc:
        if not str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
            raise


def evaluate(text,template,x,width,lo,hi):
    left,right=template.split(MARK)
    if not (text.startswith(left) and text.endswith(right) and len(text)>len(left)+len(right)):
        return dict(category='out_of_scope')
    expr=text[len(left):-len(right)]
    obs=values(x,width,expr)
    if obs is None or not compiles(text):
        return dict(category='invalid')
    bad=[k for k,v in enumerate(obs) if v!=int(k in range(lo,hi+1))]
    return dict(category='mismatch' if bad else 'pass',errors=len(bad),trace=pin(str(obs)),
                first=min(bad,default=None),copied=expr==f'{x} == {lo}')


def controls():
    items=[]
    for name,x,width,lo,hi,src,old,native,lifted in examples():
        require(compiles(src) and terminal(name,src)=='pass','Invalid original')
        for site,template in [('native',native),('lifted',lifted)]:
            for kind,expr in [('original',old),('different',f'{x} >= {lo} && {x} < {hi+1}'),
                              ('starter',f'{x} == {lo}'),('late',f'{x} >= {lo} && {x} <= {hi+1}')]:
                text=template.replace(MARK,expr)
                result=evaluate(text,template,x,width,lo,hi)
                n={'original':0,'different':0,'starter':hi-lo,'late':1}[kind]
                require(result.get('errors')==n,'Gate control failed '+name+'/'+kind)
                verdict=terminal(name,text)
                if kind!='late':
                    require(verdict==('transition_mismatch' if n else 'pass'),'Control not witnessed '+name)
                items.append(dict(name=name,site=site,kind=kind,source=pin(text),terminal=verdict,**result))
    return items


def grade(rows):
    out=[]
    for y,(t,params) in zip(rows,tasks(),strict=True):
        require(t['id']==y['id'],'Wrong transfer prompt')
        text=y['text'].strip()
        result=evaluate(text,*params)
        if result['category'] in ('pass','mismatch'):
            result['terminal']=terminal(t['id'].split('/')[0],text)
            if result['category']=='pass' and result['terminal']!='pass':
                result['category']='terminal_rejected'
        out.append(dict(id=t['id'],source=pin(text),**result))
    return dict(rows=out)


def analysis(runs,get,validate):
    from .review import model
    parents={r['run'].replace('returnrtl','native'):r['result'] for r in get('returnrtl.ndjson.gz')}
    require(len(runs)==7 and {r['run'] for r in runs}==set(parents),'Missing adapter')
    if validate:
        require(controls()==get('native-control.ndjson.gz')[0],'Control change')
    inp=data()
    out={}
    for r in runs:
        key=r['run']
        x=model(r,{'returnrtl-fit.json':returnrtl.synthetic()[0],'native-test.json':inp},'module_fit')
        cfg=x['plan']
        parent=parents[key]
        require(cfg.get('adapter')==parent.get('adapter') and x['weights']==parent['weights']
                and cfg['arm']=='base' and cfg['max_tokens']==cfg['short_tokens']==1280,'Wrong parent')
        if validate:
            require(grade(x['rows'])==r['grade'],'Changed native answer')
        by=out[key]={}
        for t,y,b in zip(inp['test'],x['rows'],r['grade']['rows'],strict=True):
            require(t['id']==b['id']==y['id'] and b['source']==pin(y['text'].strip()),'Reply changed')
            counts=by.setdefault(t['id'].split('/',1)[1],Counter())
            counts.update(n=1,copy=b.get('copied',False),length=y['stop']=='length')
            counts[b['category']]+=1
            counts.update(observed_pass=b.get('terminal')=='pass')
    return out


@lru_cache(None)
def terminal(name,text):
    """Run archived functional checks independently from the new edit contract."""
    from research.phase_ii import swd
    from research.phase_iv import page_suite,page_path
    from research.phase_iv5 import trailer
    from research.phase_iv6 import observers
    from . import repeat_edges as edge,contracts
    iv=Path(os.environ['IV'])
    if name=='read':
        checks=[swd.simulate(iv,swd.material(i),text)['status'] for i in (1,9)]
        require(set(checks)<={'pass','counterexample'},'SWD run failed')
        return 'pass' if checks==['pass','pass'] else 'transition_mismatch'
    _,path,n,*_=next(s for s in SITES if s[0]==name)
    with (REPORT.parents[2]/path).open() as f:
        slot=json.loads(next(s for i,s in enumerate(f,1) if i==n))['slot']
    with TemporaryDirectory() as td:
        root=Path(td)
        pages={'page_acyclic':page_path.Grader,'page_ingress':page_suite.check.Grader,'flash':trailer.Grader}
        if name in ('monitor','radio'):
            g=observers.materialize(slot,root/'w',iv)[2]
        elif name in pages:
            g=pages[name](page_suite.inventory()[slot['task']],iv)
        elif name=='uart':
            from task_families.edge_capture.design import objects
            g=contracts.verifier('edge_capture',next(c for c in objects() if c.name==slot['task']))
        else:
            mod,c=next((m,c) for m,c,_ in edge.tasks() if c.name==slot['task'])
            g=contracts.verifier(mod,c)
        p=root/'target.sv'
        p.write_text(text)
        result=g.evaluate(p,'terminal') if hasattr(g,'evaluate') else g.grade(p,root/'t','terminal')
        require(result['reward'] in (0,1),'Unjudged terminal')
        return result['category']


if __name__=='__main__':
    dest=Path(sys.argv[1])
    if len(sys.argv)>2:
        write(dest/'native-check.json',controls())
        write(dest/'native-test.json',data())
    else:
        write(dest/'grade.json',grade(read(dest/'result.json')['rows']))

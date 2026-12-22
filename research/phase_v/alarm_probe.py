"""Isolate reset alarm suppression without rewriting the submitted scoreboard's state."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import re
from types import SimpleNamespace

from research.phase_iv6.coverage import require,freeze
from . import paired_audit,review_results as study,review_challenge as history,consume

sim = study.rp.sim


def alarm(p,text,mode):
    require(p.observer and p.family in ('sampled_receiver','display_monitor') and
            p.inputs[0]==(1,'rst') and mode in ('mask','compare','original'),'Unsupported intervention')
    if mode=='original':
        return text
    core,n = re.subn(r'\bmodule\s+target\b','module subject',text)
    require(n==1,'Unexpected module')
    observed = ','.join('got_'+name for _,name in p.outputs)
    reset = "1'b0" if mode=='mask' else '|{'+observed+'}'
    return core+'\n'+p.header+f"""
  wire raw;
  subject dut(.bad(raw), .*);
  assign bad = rst ? {reset} : raw;
endmodule
"""


def isolate(p):
    """One clean reset and one single-bit corruption per observed pin, independent of state."""
    width = sum(w for w,_ in p.outputs)
    source = (1,)+(0,)*(len(p.inputs)-1)
    idle = (0,)*len(p.outputs)
    rows = [source+idle]
    for j,(w,_) in enumerate(p.outputs):
        for b in range(w):
            rows.append(source+tuple((1<<b) if i==j else 0 for i in range(len(p.outputs))))
    shape = SimpleNamespace(inputs=p.inputs+p.outputs,outputs=[(1,'bad')],observer=False)
    return sim.edge_audit.separate(sim.pack(shape,rows,[(int(i>0),) for i in range(width+1)],1))


def jobs(industrial=False):
    idx = history.ROOT.parent/'development/review-4.jsonl'
    verified = set()
    for (_,params,r,d),old in zip(study.documents(idx.parent,idx,paired_audit.REVIEW,3),
                                  consume.authenticated(history.ROOT/'review.jsonl',paired_audit.ANSWERS),strict=True):
        _,bank,p,left,right = params
        require(old['trial']==r['trial'] and old['source']==r['source'],'Trial drift')
        if not (p.observer and r['submitted']):
            continue
        focus = not r['reward'] and old['response']=='own'
        if industrial and not focus:
            continue
        grade = bank.engine.Grade(p)
        def subject(src):
            require(not grade.policy(src),'Outside HDL subset')
            return sim.ports.strip_comments(src)
        reset = isolate(p)
        if not industrial and p.name not in verified:
            verified.add(p.name)
            for k in bank.engine.design.LEGAL:
                good = subject(p.source(k))
                for mode in ('original','mask','compare'):
                    yield p.name,k,'isolated',mode,reset,alarm(p,good,mode),None
        materials = dict(isolated=reset,terminal=grade.steps.material(p,'terminal'),
                         heldout=grade.steps.material(p,'heldout'),interruption=sim.schedules(bank,p))
        for j,drive in enumerate(study.m.review.response.stimuli(bank,left,right)):
            materials['contrast'+str(j)] = drive[int(p==right)]
        src = subject(d['submission'])
        for check,material in materials.items():
            if industrial and check not in ('isolated','terminal'):
                continue
            for mode in ('original','compare'):
                yield p.name,r['trial'],check,mode,material,alarm(p,src,mode),r['source']


def run(prefix,industrial=False):
    for task,trial,kind,arm,m,src,h in jobs(industrial):
        result = sim.challenge.simulate(prefix,m,src)
        require(result['status'] in ('pass','counterexample'),'Nonfunctional outcome')
        if h is None:
            require((arm=='mask')==(result['status']=='counterexample'),'Invalid alarm control')
        yield dict(task=task,control=trial+'-'+kind+'-'+arm,trial=trial,check_name=kind,arm=arm,
                   delivery=h,length=m[2],source=sim.fingerprint(src),bench=sim.fingerprint(m[0]),
                   vectors=sim.fingerprint(m[1]),expect=sim.observation(result)),m,src


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    opt = parser.parse_args()
    rows = [r for r,_,_ in run(opt.prefix)]
    print(Counter((r['check_name'],r['arm'],r['expect']['status']) for r in rows if r['delivery']))
    print(freeze(opt.out,rows))

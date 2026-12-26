"""Derive a slot-window exercise from a real omitted-tail repair. Test actual RTL."""
from collections import Counter
from random import Random
from pathlib import Path
import gzip,json,re,sys
from . import coverage_bits as bits,systems,contracts,pins,whole,judge
from .holdout import REPORT
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import read,write

DEVICES={
 'aperture':('sample_slot','integrate','Add valid samples modulo 256 in the exposure window.',
             'data_q + d[7:0]',((6,16),(6,20),(12,22),(12,26))),
 'peak':('bin_idx','observe_bin','Keep the largest unsigned byte in the selected bins.',
             'd[7:0] > data_q ? d[7:0] : data_q',((11,23),(11,24),(22,34),(22,35))),
 'serial_byte':('beat_no','capture_bit','Shift the last eight selected bits into a byte, newest at bit zero.',
             '{data_q[6:0],d[0]}',((13,20),(13,21),(31,38),(31,39))),
 'dropout':('period_q','watch','Count sampled cycles with no carrier, d[0] low, during the watch interval.',
            "data_q + !d[0]",((4,18),(4,31),(19,33),(19,46)))
}
REAL='swd'
CASES=[(k,lo,hi) for k,v in DEVICES.items() for lo,hi in v[-1]]
CASES.extend((REAL,lo,36) for lo in [6,17,29,33])
ROLES=['inclusive','boundary','count','source','inferred']


def names(key):
    return ('offset','include_bit') if key==REAL else DEVICES[key][:2]


def requirement(x,low,high,role):
    tail={'inclusive':f'Last included slot: {high}.',
          'boundary':f'First excluded slot after the window: {high+1}.',
          'count':f'Number of consecutive included slots: {high-low+1}.'}
    return f'{x} is an unsigned 6-bit slot index. First included slot: {low}. '+tail[role]


def request(x,out,low,intro):
    return (intro+f'\nassign {out} = {x} == {low};\nRepair this one-bit gate. Return only assign {out} = '
            f'expression; using {x} and integer constants.')


def solution(x,out,lo,hi):
    return f'assign {out} = {x} >= {lo} && {x} <= {hi};'


def train():
    from random import Random
    rng=Random(12295)
    avoid={(l,h) for k,l,h in CASES}
    windows=[(l,h) for l in range(1,44) for h in range(l+1,min(61,l+23)) if (l,h) not in avoid]
    rng.shuffle(windows)
    a={'explicit':[],'mixed':[]}
    for i,(lo,hi) in enumerate(windows[:192]):
        x=rng.choice('cursor step_q index_q phase ptr period cycle sample_no slot_id position tap'.split())
        dst=rng.choice('valid enabled active pass_data shift_in keep_bin select_slot fire use_sample enable_q'.split())
        for arm,rows in a.items():
            role='boundary' if arm=='mixed' and i%2 else 'inclusive'
            rows.append(dict(prompt=request(x,dst,lo,requirement(x,lo,hi,role)),
                    answer=solution(x,dst,lo,hi),bounds=[lo,hi]))
    return a


def parent():
    case,=map(json.loads,gzip.open(REPORT/'return.ndjson.gz'))
    src,=[s for k,s in bits.candidates(case['history']) if pin(s)==bits.PARENT]
    return src


def render(key,lo,line,old):
    x,dst=names(key)
    if key==REAL:
        src=old.replace("offset <= 6'd32",f"offset <= 6'd{lo-1}").replace("(offset == 6'd33)",dst)
        return src.replace('logic parity;',f'logic parity;\nwire {dst};\n'+line)
    return whole.HEADER+f"""
reg [5:0] {x};
reg [7:0] data_q;
wire {dst};
{line}
always @(posedge clk) begin
 if (rst) begin {x}<=0; data_q<=0; end
 else if (d[8]) begin
  {x}<={x}+1;
  if ({dst}) data_q <= {DEVICES[key][3]};
 end
end
assign y={{2'b00,{x},data_q}};
endmodule"""


def oracle(key,lo,hi,seed):
    rng=Random(seed)
    seq=[]
    expected=[]
    # Enumerate all 64 slots in every frame, with stalls. Deliberately put a
    # single large/nonzero sample at each individual position.
    for spike in range(64):
        seq.append((1,rng.randrange(512)))
        expected.append(0)
        segment=[]
        value=0
        for j in range(64):
            if rng.randrange(4)==0:
                seq.append((0,255))
                expected.append(256*j+value)
            v=255 if j==spike else (0 if seed==5 else rng.randrange(256))
            if lo<=j<=hi:
                segment.append(v)
                if key=='aperture':
                    value=sum(segment)%256
                elif key=='peak':
                    value=max(segment)
                elif key=='serial_byte':
                    value=sum((a%2)<<k for k,a in enumerate(reversed(segment[-8:])))
                elif key=='dropout':
                    value=sum(a%2==0 for a in segment)
                else:
                    raise ValueError(key)
            seq.append((0,256+v))
            expected.append(256*((j+1)%64)+value)
    return seq,expected


def tasks():
    old=parent()
    c,=[c for c in bits.audit.design.objects() if c.name=='collector_padded_device_v1']
    tests=[]
    for key,lo,hi in CASES:
        x,dst=names(key)
        body=render(key,lo,f'assign {dst} = {x} == {lo};',old)
        details=(c.spec().split('Submit ')[0]+'\nA preceding parity update covers slots 5 through '
                 f'{lo-1}. The faulty condition should include all remaining payload slots, '
                 'excluding the parity bit.' if key==REAL else
                 DEVICES[key][2]+f' The active segment runs from slot {lo} up to but not including {hi+1}.')
        for role in ROLES:
            if role=='source':
                intro=body+'\n'+requirement(x,lo,hi,'boundary')
            elif role=='inferred':
                intro=details+'\n'+body
            else:
                intro=requirement(x,lo,hi,role)
            tests.append(dict(id=f'{key}/{lo}/{hi}/{role}',object=key,role=role,lo=lo,hi=hi,
                              prompt=request(x,dst,lo,intro)))
    require(len(tests)==len({t['prompt'] for t in tests})==100,'Ambiguous test')
    return dict(test=tests)


def admissible(text,x,dst):
    return (judge.allowed(text,dst,' '+x+' ') and
            bool(re.fullmatch(r'assign\s+'+dst+r'\s*=\s*[a-zA-Z0-9_\s<>!=()&|\x27+?-]+;',text)))


def decision(x,dst,text):
    core=(whole.HEADER+'\nwire [5:0] '+x+' = d[5:0];\nwire '+dst+';\n'+text+
          '\nassign y='+dst+';\nendmodule')
    return pins.simulate(core,[(0,i) for i in range(64)])[0]


def verify(outputs,accept=admissible):
    old=parent()
    c,=[c for c in bits.audit.design.objects() if c.name=='collector_padded_device_v1']
    g=contracts.verifier('read_collector',c)
    cache={}
    reports=[]
    for t,out in zip(tasks()['test'],outputs,strict=True):
        require(t['id']==out['id'],'Mismatched prediction')
        key,lo,hi=t['object'],t['lo'],t['hi']
        x,dst=names(key)
        line=out['text'].strip()
        descriptor=(key,lo,hi,line)
        if descriptor not in cache:
            r=dict(category='invalid',passed=False,answer=pin(line))
            cache[descriptor]=r
            if accept(line,x,dst):
                try:
                    trace=decision(x,dst,line)
                except ValueError as exc:
                    if not str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
                        raise
                    r.update(category='compile_or_unknown')
                else:
                    wrong=[i for i,v in enumerate(trace) if v!=int(lo<=i<=hi)]
                    src=render(key,lo,line,old)
                    if key==REAL:
                        checks=[systems.check(g,src,k)['category'] for k in ('terminal','heldout')]
                    else:
                        checks=[]
                        for seed in [5,623]:
                            seq,ref=oracle(key,lo,hi,seed)
                            actual,_=pins.simulate(src,seq)
                            checks.append('pass' if actual==ref else 'transition_mismatch')
                    ok=checks==['pass','pass']
                    r.update(passed=not wrong and ok,category='gate' if wrong else 'pass' if ok else 'system',
                             errors=wrong,source=pin(src),checks=checks)
        reports.append(dict(id=t['id'],**cache[descriptor]))
    return dict(rows=reports)


def controls():
    answers=[dict(id=t['id'],text=solution(*names(t['object']),t['lo'],t['hi']-int(t['role']=='boundary')))
             for t in tasks()['test']]
    checks=verify(answers)['rows']
    require(all(x['passed']==(t['role']!='boundary') and
                (x['passed'] or x['errors']==[t['hi']] and x['checks']==['transition_mismatch']*2)
                for t,x in zip(tasks()['test'],checks,strict=True)),'Weak interval control')
    examples=[]
    for row in train()['mixed']:
        d=row['answer'].split()
        values=decision(d[3],d[1],row['answer'])
        lo,hi=row['bounds']
        require(values==[int(lo<=i<=hi) for i in range(64)],'Invalid target')
        examples.append(pin(str(values)))
    return dict(micro=examples,checks=checks)


if __name__=='__main__':
    path=Path(sys.argv[1])
    if len(sys.argv)>2:
        control=controls()
        write(path/'interval-check.json',control)
        write(path/'interval-fit.json',train())
        write(path/'interval-test.json',tasks())
        print(len(control['micro']),len(control['checks']))
    else:
        results=verify(read(path/'result.json')['rows'])
        write(path/'grade.json',results)
        print(path.name,Counter(r['id'].split('/')[-1] for r in results['rows'] if r['passed']))


def analysis(runs,control,validate=False):
    from .review import model,arms
    if validate:
        require(controls()==control,'Missing interval control')
    require(len(runs)==5 and {r['run'] for r in runs}==arms('interval',['explicit','mixed']),'Wrong cohort')
    trainset,test=train(),tasks()
    out={}
    for run in runs:
        x=model(run,{'interval-fit.json':trainset,'interval-test.json':test},'sft')
        cfg=x['plan']
        require(cfg['size']=='15' and cfg['lr']==5e-5 and cfg['max_tokens']==64 and
                'adapter' not in cfg,'Different learner')
        if validate:
            require(verify(x['rows'])==run['grade'],'Window grade drift')
        per={}
        pairs={}
        for t,y,g in zip(test['test'],x['rows'],run['grade']['rows'],strict=True):
            require(t['id']==y['id']==g['id'] and pin(y['text'].strip())==g['answer'],'Bad gate id')
            b=per.setdefault(t['role'],Counter())
            if t['object']==REAL:
                b.update(swd=g['passed'],derived_n=1)
                if t['lo']==33:
                    b['original_interval']=g['passed']
            else:
                b.update(n=1,success=g['passed'],invalid='errors' not in g,system_only=g.get('checks')==['pass']*2)
                pairs.setdefault((t['role'],t['object'],t['lo']),[]).append(g)
        for (role,_,_),group in pairs.items():
            a,b=group
            per[role].update(both=a['passed'] and b['passed'],identical=a['answer']==b['answer'])
        out[run['run']]=per
    return out

"""Change one byte enable at a time in the actual W1C submissions."""
from hashlib import sha256
from pathlib import Path

from research.cross_model_fifo_edit import ROOT,read,require,dump,sha,run_pins
from research.cross_model_append import collisions
from task_families.diagnostics_v1 import generate,objects,bench,oracle

BASE='apb_register_r1_w1c_peers_wait1_v1'
TRIAL='327bf52750f2dd734df7-01'
OUTPUT=ROOT/'strobe-sensitivity.json'


def origin(provider):
    require(provider in ('deepseek','qwen'),'Unknown provider')
    path=ROOT/'training'/f'{provider}-{TRIAL}.json'
    d=read(path)
    c=generate.material(BASE,'isolate')[3]['contract']
    raw=d['submission'].encode()
    seq=objects.parse(c,raw)
    terminal=d['terminal']
    require(d['trial']==path.stem and d['task']['task_id']=='diag_isolate_'+BASE and
            d['initial']['spec.md']==(Path('tasks')/d['task']['task_id']/'spec.md').read_text()
            and terminal['source_sha256']==sha256(raw).hexdigest() and terminal['verification_complete']
            and terminal['evaluation_role']=='terminal' and terminal['checked']==len(seq)*6
            and terminal['reward']==int(not collisions(c,seq)),'Different terminal submission')
    return path,c,seq


def sweep(c,seq):
    for i,(address,s,data) in enumerate(seq):
        for strobe in range(16):
            if strobe!=s:
                yield i,strobe,seq[:i]+[[address,strobe,data]]+seq[i+1:]


def study(compiler,runtime):
    records={}
    for provider in ('deepseek','qwen'):
        path,c,seq=origin(provider)
        cases=[]
        for i,k,variant in [(None,None,seq),*sweep(c,seq)]:
            r=run_pins(c,'isolate',variant,compiler,runtime)
            pairs=collisions(c,variant)
            require(r['reward']==int(not pairs) and r['checked']==6*len(seq),
                    'Pins and model disagree')
            cases.append(dict(row=i,strobe=k,pairs=pairs,**r))
        records[provider]=dict(projection=sha(path),runs=cases,
            changed_outcomes=sum(v['reward']!=cases[0]['reward'] for v in cases[1:]))
    return dict(schema='w1c-strobe-sweep-v1',records=records,industrial_admission=False,
                model_calls=0,source={Path(f).name:sha(f) for f in
                (__file__,generate.__file__,objects.__file__,bench.__file__,oracle.__file__,
                 run_pins.__code__.co_filename,collisions.__code__.co_filename)})


def verify(data):
    for provider in ('deepseek','qwen'):
        path,c,seq=origin(provider)
        records=data['records'][provider]
        cases=records['runs']
        require(records['projection']==sha(path) and len(cases)==1+15*len(seq)
                and len({v['stimulus'] for v in cases})==len(cases),'Missing experiment')
        for (i,k,v),r in zip([(None,None,seq),*sweep(c,seq)],cases):
            require((r['row'],r['strobe'])==(i,k) and r['pairs']==collisions(c,v)
                    and r['reward']==int(not r['pairs']) and r['checked']==6*len(v)
                    and r['bench']==sha256(bench.render(c,v,'terminal')).hexdigest(),
                    'Strobe binding changed')
        require(sum(v['reward']!=cases[0]['reward'] for v in cases[1:])==records['changed_outcomes'],
                'Unmatched count')
    q=data['records']['qwen']['runs']
    require(q[0]['pairs']==[['direct','reserved_write']] and
            [(v['row'],v['strobe']) for v in q if v['reward']]==[(0,k) for k in (4,5,7,12,14)],
            'Different one-cell repair set')
    return {k:(len(v['runs']),v['changed_outcomes']) for k,v in data['records'].items()}


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--simulate',action='store_true')
    data=read(OUTPUT)
    if p.parse_args().simulate:
        require(study(['iverilog'],['vvp'])==data,'New sweep differs')
    print(verify(data))

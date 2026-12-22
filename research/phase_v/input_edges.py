"""Follow-up challenge for silent scoreboard defects. Vary true inputs, keep observations clean."""
from argparse import ArgumentParser
from pathlib import Path
from types import SimpleNamespace
from research.phase_iv6.coverage import freeze, require
from task_families.contrast_trace.design import pairs
from . import pin_faults as pins, consume

TRACES = '600142e8e7ca4d63f124696214daa1cb17186f2c4eb039be77f4c041ae01ea35'
sim = pins.sim


def fragments(d,seq):
    require(seq and seq[0][0]==1,'Missing reset')
    begin = 0
    for i,x in enumerate(seq):
        if x[0]:
            begin = i
            continue
        for j,(width,name) in enumerate(d.inputs):
            if j and width==1:
                new = list(x)
                new[j] ^= 1
                yield dict(cycle=i,pin=name,value=new[j],begin=begin),seq[begin:i]+[tuple(new)]+seq[i+1:i+4]


def tables(bank,device,checker):
    seq = [x for x,y in pins.driver(bank,checker)]
    runs = list(fragments(device,seq))
    schedule = [x for _,steps in runs for x in steps]
    pred = bank.engine.Grade(device).steps.predict
    expected = [tuple(map(int,row)) for row in pred(device,schedule)]
    monitor = SimpleNamespace(inputs=device.inputs+device.outputs,outputs=[(1,'bad')],observer=False)
    rows = [x+y for x,y in zip(schedule,expected,strict=True)]
    wires = sim.edge_audit.separate(sim.pack(device,schedule,expected,1))
    clean = sim.edge_audit.separate(sim.pack(monitor,rows,[(0,)]*len(rows),1))
    return runs,wires,clean


def witness(runs,index):
    for delta,seq in runs:
        if index<len(seq):
            return dict(delta,offset=index-(delta['cycle']-delta['begin']))
        index -= len(seq)
    raise ValueError('Invalid counterexample index')


def follow(root,prefix):
    by_task = pins.inputs(root)
    prior = {r['trial']:r for r in consume.authenticated(pins.DATA/'traces.jsonl',TRACES)
             if 'trial' in r and r.get('errors')=={}}
    require(len(prior)==587,'Recheck scope')
    for pair in pairs():
        bank = pair.bank
        for d,o in zip(pair.devices,pair.observers,strict=True):
            runs,wires,clean = tables(bank,d,o)
            for obj,mat in [(d,wires),(o,clean)]:
                for label in bank.engine.design.LEGAL:
                    proof = sim.run(bank,obj,mat,obj.source(label),prefix)
                    require(proof['status']=='pass','Control discrepancy '+obj.name+str(proof))
                    yield dict(proof,control=label,fragments=len(runs))
            for r,text in by_task[o.name]:
                t = r['trial']
                if t not in prior:
                    continue
                base = prior.pop(t)
                require(base['source']==r['source'] and base['current']==r['current_reward'],'Changed enrollment')
                proof = sim.run(bank,o,clean,text,prefix)
                change = witness(runs,proof['index']) if proof['status']=='counterexample' else None
                yield dict(proof,trial=t,raw=r['reward'],current=r['current_reward'],change=change)
    require(not prior,'Incomplete enrollment')


def designs(root,prefix):
    tasks = {d.name for pair in pairs() for d in pair.devices}
    table = pins.inputs(root,tasks)
    for pair in pairs():
        for d,o in zip(pair.devices,pair.observers,strict=True):
            _,wires,_ = tables(pair.bank,d,o)
            for r,text in table[d.name]:
                if r['current_reward']!=1:
                    continue
                proof = sim.run(pair.bank,d,wires,text,prefix)
                yield dict(proof,trial=r['trial'],raw=r['reward'],current=1)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    cli.add_argument('--designs',action='store_true')
    args = cli.parse_args()
    check = designs if args.designs else follow
    print(freeze(args.out,check(args.root,args.prefix)))

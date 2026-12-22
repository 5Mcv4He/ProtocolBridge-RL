"""Independent activation sequences for previously undetected checker failures."""
from argparse import ArgumentParser
from itertools import product
from pathlib import Path
from types import SimpleNamespace

from .input_edges import consume,freeze,pairs,pins,require,sim

EDGES = '8d9618ebc02ca505cc2466da773a928af494f3e8cfa35c9eefc9c5d5ece9f407'
DESIGNS = 'a71fe01a7092b8c0b63986cb1fa1c9d04fabdf309dbad8c03c01fb7627638989'


def bursts():
    # Both tags in flight. Drive responses and allocations together even under reset.
    for t,same,two,err,req,rst in product((0,1),repeat=6):
        u = t if same else 1-t
        yield (1,0,0,0,0,0,0,0)
        yield (0,1,t,two,255,0,t,0)
        yield (0,1,1-t,1,15,0,t,0)
        yield (rst,req,u,1,93,1,t,err)
        for tag in [t,1-t,t,1-t,t]:
            yield (0,0,tag,0,0,1,tag,0)


def frames():
    # Retry every possible failure position. Restart after a prefix of a failed line.
    for line,pos,restart,pause in product(range(3),range(5),(0,1),(0,1)):
        yield (1,1,1,1,255)
        for i in range(line*5+pos+1):
            fail = i==line*5+pos
            yield (0,1,int(i==0),int((i%5==4)^fail),255-i)
        if pause:
            yield (0,0,1,1,4)
        for i in range(15):
            yield (0,1,int(i==0 and restart),int(i%5==4),1+i*17)


def posted():
    for addr,strobe,wait,stop in product(range(4),range(4),(0,1),range(4)):
        yield (1,1,1,1,3,1,65535,3)
        yield (0,1,0,0,addr,1,0xabc1,strobe)
        if wait:
            yield (0,1,1,0,2,1,0,0)
        yield (int(stop==1),int(stop!=2),1,1,0,0,5,3)
        yield (int(stop==3),1,0,1,addr,0,0,3)
        yield (0,1,1,1,0,0,0,0)
        yield (0,0,0,0,0,0,0,0)


DRIVERS = dict(burst_audit=bursts,display_monitor=frames,bus_controller=posted)


def cases():
    edges = consume.authenticated(pins.DATA/'edges.jsonl',EDGES)
    designs = consume.authenticated(pins.DATA/'designs.jsonl',DESIGNS)
    rows = [x for x in [*edges,*designs] if 'trial' in x and x['family'] in DRIVERS]
    require(len([x for x in rows if x['current']==0 and x['status']=='pass'])==10,'Scope drift')
    return {x['trial']:x for x in rows}


def review(root,prefix):
    scope = cases()
    table = pins.inputs(root,{r['task'] for r in scope.values()})
    for pair in pairs():
        bank = pair.bank
        for d,o in zip(pair.devices,pair.observers,strict=True):
            if d.family not in DRIVERS:
                continue
            seq = list(DRIVERS[d.family]())
            gold = [tuple(map(int,y)) for y in bank.engine.Grade(d).steps.predict(d,seq)]
            monitor = SimpleNamespace(inputs=d.inputs+d.outputs,outputs=[(1,'bad')],observer=False)
            healthy = [x+y for x,y in zip(seq,gold,strict=True)]
            for target,params in [(d,(d,seq,gold)),(o,(monitor,healthy,[(0,)]*len(seq)))]:
                mat = sim.edge_audit.separate(sim.pack(*params,1))
                for label in bank.engine.design.LEGAL:
                    result = sim.run(bank,target,mat,target.source(label),prefix)
                    require(result['status']=='pass','Legal control failed')
                    yield dict(result,control=label)
                for row,text in table[target.name]:
                    t = row['trial']
                    if t in scope:
                        prev = scope.pop(t)
                        require(row['source']==prev['source'] and row['current_reward']==prev['current'],
                                'Changed participant')
                        result = sim.run(bank,target,mat,text,prefix)
                        yield dict(result,trial=t,current=prev['current'],previous=prev['status'])
    require(not scope,'Incomplete replay')


def minimal(root,prefix):
    """Delete cycles and clear input fields to a local fixed point. Keep the actual last event."""
    rows = [r for r in consume.authenticated(pins.DATA/'overlap.jsonl',
            '6c5d268834d0bbc36fb157ebe864eaeb637865a33089aa19e5007c022b7ac453')
            if r.get('current')==0 and r['previous']=='pass']
    require(len(rows)==10,'Unexpected residual set')
    table = pins.inputs(root,{r['task'] for r in rows})
    for pair in pairs():
        for d,o in zip(pair.devices,pair.observers,strict=True):
            if o.name not in table:
                continue
            inputs = list(DRIVERS[d.family]())
            for r in rows:
                if r['task']!=o.name:
                    continue
                text = consume.single(text for info,text in table[o.name] if info['trial']==r['trial'])
                raw = sim.ports.strip_comments(text)
                require(r['status']=='counterexample' and pins.rp.fingerprint(text)==r['source'],'Missing failure')
                reduced,mat,proof = shrink(pair.bank,d,o,inputs[:r['index']+1],raw,r['actual'],prefix)
                for label in pair.bank.engine.design.LEGAL:
                    ctrl = sim.run(pair.bank,o,mat,o.source(label),prefix)
                    require(ctrl['status']=='pass','Rejected legal checker')
                yield dict(task=o.name,trial=r['trial'],control=r['trial'],delivery=r['source'],
                           source=pins.rp.fingerprint(raw),bench=pins.rp.fingerprint(mat[0]),
                           vectors=pins.rp.fingerprint(mat[1]),length=len(reduced),
                           expect=sim.observation(proof),stimulus=reduced),mat,raw


def shrink(bank,d,o,start,raw,actual,prefix):
    predict = bank.engine.Grade(d).steps.predict
    shape = SimpleNamespace(inputs=d.inputs+d.outputs,outputs=[(1,'bad')],observer=False)
    def replay(seq):
        expected = [tuple(map(int,y)) for y in predict(d,seq)]
        drive = [x+y for x,y in zip(seq,expected,strict=True)]
        mat = sim.edge_audit.separate(sim.pack(shape,drive,[(0,)]*len(seq),1))
        result = sim.run(bank,o,mat,raw,prefix)
        if result.get('index')==len(seq)-1 and result.get('actual')==actual:
            return mat,result
    def alternatives(seq):
        for i in range(len(seq)-1):
            if i or seq[1][0]:
                yield seq[:i]+seq[i+1:]
        for i,x in enumerate(seq):
            for j in range(1,len(x)):
                if x[j]:
                    yield seq[:i]+[x[:j]+(0,)+x[j+1:]]+seq[i+1:]
    seq = start
    while True:
        for alt in alternatives(seq):
            if replay(alt):
                seq = alt
                break
        else:
            mat,proof = replay(seq)
            return [list(x) for x in seq],mat,proof


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    print(freeze(args.out,review(args.root,args.prefix)))

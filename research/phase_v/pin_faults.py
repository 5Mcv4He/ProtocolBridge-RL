"""Cross every observed bit with every public cycle of a synchronous scoreboard."""
from collections import Counter, defaultdict
from pathlib import Path
import os
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from research.phase_iv6.coverage import freeze, require
from . import consume, diversity, rule_pairs as rp, snapshots

V = snapshots.CLOCKED
sim = rp.sim
DATA = V.directory.parent/'pin-faults'


def devices():
    for (bank,p,q),meta in zip(rp.pairs(),consume.authenticated(rp.release.DATA/'results/rule-pairs.jsonl',
                                                               rp.PIN),strict=True):
        require([p.name,q.name]==meta['tasks'],'Task drift')
        if p.observer:
            for device in (p,q):
                yield bank,device


def driver(bank,d):
    steps = bank.engine.Grade(d).steps
    rows = steps.drivers(d,'public') if bank.stem=='supervisors' else steps.drivers(d,*steps.STAGES['public'])
    seq = [tuple(map(int,x)) for x in rows]
    require(seq[0][0]==1 and d.observer and d.inputs[0]==(1,'rst'),'Expected synchronous reset')
    gold = [tuple(map(int,x)) for x in steps.predict(d,seq)]
    return list(zip(seq,gold,strict=True))


def masks(w,n):
    require(w>=2 and n>6,'Insufficient lanes or history')
    yield 'clean',[0]*n
    for shift in range(w):
        yield 'single',[(1<<((i+shift)%w)) for i in range(n)]
    yield 'double',[0 if i%2 else (1<<(i%w)) | (1<<((i+1)%w)) for i in range(n)]
    yield 'burst',[(1<<w)-1 if i%5 in (1,2,3) else 0 for i in range(n)]


def prepare(bank,d):
    """True inputs repeat unchanged. Only observed pins differ. The clock always advances."""
    base = driver(bank,d)
    w = sum(k for k,_ in d.outputs)
    config = SimpleNamespace(inputs=d.inputs+d.outputs,outputs=[(1,'bad')],observer=False)
    # Generate the proven port binding and sampling schedule, then vary the observed word.
    _,raw,_ = sim.pack(config,[x+y for x,y in base],[(0,)]*len(base),1)
    rows = raw.splitlines()
    labels,words = [],[]
    for mode,seq in masks(w,len(base)):
        for i,(row,mask) in enumerate(zip(rows,seq,strict=True)):
            labels.append((mode,i,mask))
            words.append(f'{int(row,2)^(mask<<1)^int(mask!=0):0{len(row)}b}')
    tb,_,count = sim.edge_audit.separate(sim.pack(config,[base[0][0]+base[0][1]]*len(labels),
                                                   [(0,)]*len(labels),1))
    return (tb,'\n'.join(words)+'\n',count),labels


def stream(tb):
    # Reuse all clock and stimulus statements. A mismatch must not mask later errors.
    begin,end = tb.index('    if(answer!==actual)'),tb.index('    #1 clk=1;')
    return tb[:begin]+'    $write("%b",actual);\n'+tb[end:].replace('$finish;','$finish(0);')


def observe(material,text,prefix):
    tb,mem,n = material
    lib = prefix.resolve()/'lib/ivl'
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        (p/'input.mem').write_text(mem)
        (p/'monitor.sv').write_text(stream(tb))
        (p/'target.sv').write_text(sim.ports.strip_comments(text))
        for tool,flags in [('iverilog',['-B',lib,'-g2012','-s','monitor','-o','unit','monitor.sv','target.sv']),
                           ('vvp',['-M',lib,'unit'])]:
            run = subprocess.run([prefix.resolve()/'bin'/tool,*flags],cwd=p,timeout=12,
                                 env={'PATH':os.defpath,'TMPDIR':tmp},capture_output=True,
                                 stdin=subprocess.DEVNULL,check=True,text=True)
    values,mark = run.stdout[:n],run.stdout[n:].strip()
    require(len(values)==n and set(values)<=set('01xz') and mark==f'COMPLETE {n}','Incomplete trace')
    return values


def describe(labels,values):
    faults = Counter()
    first = None
    for j,((mode,i,mask),bit) in enumerate(zip(labels,values,strict=True)):
        if bit==str(int(mask!=0)):
            continue
        kind = 'unknown' if bit not in '01' else 'miss' if mask else 'false_alarm'
        faults[mode+'_'+kind] += 1
        if first is None:
            first = dict(index=j,mode=mode,cycle=i,mask=mask,actual=bit)
    return dict(errors=dict(faults),first=first,response=rp.fingerprint(values),samples=len(values))


def inputs(root,targets=None):
    records = {r['trial']:r for r in consume.rows(root,V.current,phase='V')}
    scope = dict(V.validate()[0]['scope'],manifest=V.manifest,
                 formal_index=rp.release.FORMAL.relative_to(rp.release.DATA),
                 extra_index=rp.release.EXTRA.relative_to(rp.release.DATA))
    chosen = {d.name for _,d in devices()} if targets is None else set(targets)
    table = defaultdict(list)
    for name,doc in diversity.documents(rp.release.DATA,scope):
        key = doc['slot']['trial']
        r = records.pop(key)
        if r['task'] not in chosen:
            continue
        require(name==r['window'] and r['reward']==doc['audit']['reward'],'Record drift')
        src = doc.get('submission')
        if src is not None:
            require(r['submitted'] and rp.fingerprint(src)==r['source'],'Unexpected delivery')
        table[r['task']].append((r,src))
    require(not records and set(table)==chosen,'Missing record or device')
    return table


def replay(bank,d,prefix,entries):
    material,labels = prepare(bank,d)
    base = dict(task=d.name,family=d.family,vectors=rp.fingerprint(material[1]),
                bench=rp.fingerprint(stream(material[0])))
    for kind in bank.engine.design.LEGAL:
        text = d.source(kind)
        stat = describe(labels,observe(material,text,prefix))
        require(not stat['errors'],'Rejected legal control '+d.name)
        yield dict(base,control=kind,source=rp.fingerprint(text),**stat)
    for r,text in entries:
        rec = dict(base,trial=r['trial'],role=r['study_role'],start=r['origin'],
                   source=r.get('source'),current=r['current_reward'],raw=r['reward'],
                   category=r['current_category'])
        if r['current_category'] in ('pass','transition_mismatch','capture_priority_mismatch','frame_withdrawal_mismatch'):
            require(r['current_reward'] in (0,1) and text and
                    not bank.engine.Grade(d).policy(text),'Missing supported candidate')
            rec.update(describe(labels,observe(material,text,prefix)))
        yield rec


def isolated(bank,d,entry,prefix):
    """Hold prior observations clean and change one bit only at the first false alarm."""
    r,text,cycle = entry
    require(not bank.engine.Grade(d).policy(text),'Unsupported scoreboard')
    base = driver(bank,d)
    start = max(i for i,(x,y) in enumerate(base[:cycle+1]) if x[0])
    if cycle-start>23 or cycle==start:
        return
    seq = base[start:cycle+1]
    w = sum(k for k,_ in d.outputs)
    config = SimpleNamespace(inputs=d.inputs+d.outputs,outputs=[(1,'bad')],observer=False)
    shape = [x+y for x,y in seq]
    probes = [shape]
    slots = []
    for i,(size,pin) in enumerate(d.outputs):
        for bit in range(size):
            row = list(shape[-1])
            row[len(d.inputs)+i] ^= 1<<bit
            probes.append(shape[:-1]+[tuple(row)])
            slots.append((pin,bit))
    flat = [x for block in probes for x in block]
    mat = sim.edge_audit.separate(sim.pack(config,flat,[(0,)]*len(flat),1))
    values = observe(mat,text,prefix)
    n = len(seq)
    answer = [values[i:i+n] for i in range(0,len(values),n)]
    if (answer[0]!='0'*(n-1)+'1' or any(v[:-1]!='0'*(n-1) for v in answer) or
            set(values)-set('01')):
        return
    hits = [i for i,v in enumerate(answer[1:]) if v[-1]=='0']
    if len(hits)!=1:
        return
    j, = hits
    return dict(task=d.name,family=d.family,trial=r['trial'],source=r['source'],
                start=start,cycle=cycle,pin=slots[j][0],bit=slots[j][1],width=w,
                probes=rp.fingerprint(mat[1]),response=rp.fingerprint(values))


def first_misses(bank,d,table,rows,prefix):
    texts = {r['trial']:text for r,text in table}
    for r in rows:
        if (r.get('role')=='development' and r['current']==0 and
            (r.get('first') or {}).get('mode')=='clean' and r['first']['actual']=='1'):
            item = isolated(bank,d,(r,texts[r['trial']],r['first']['cycle']),prefix)
            if item:
                yield item


def panel(root,prefix,out):
    table = inputs(root)
    out.mkdir(parents=True)
    traces,parents = [],[]
    for bank,d in devices():
        rows = list(replay(bank,d,prefix,table[d.name]))
        traces.extend(rows)
        parents.extend(first_misses(bank,d,table[d.name],rows,prefix))
    print(freeze(out/'traces.jsonl',traces))
    print(freeze(out/'parents.jsonl',parents))


if __name__=='__main__':
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    panel(args.root,args.prefix,args.out)

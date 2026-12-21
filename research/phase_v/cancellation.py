"""Independent reset-interruption challenge. Never use these cases for public tool feedback."""
from argparse import ArgumentParser
from itertools import islice
from pathlib import Path
import re
from random import Random
from types import SimpleNamespace

from research.phase_ii import challenge
from research.phase_ii.audit import require,fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import freeze,read
from task_families.clocked_services.score import pack
from verification_components.rtl_interface_v1 import ports
from . import catalog,consume,workbench,edge_audit


def schedules(bank,p):
    """Split the trace at reset. The suffix must match a separately initialized device."""
    steps = bank.engine.Grade(p).steps
    public = (steps.drivers(p,'public') if bank.stem=='supervisors'
              else steps.drivers(p,*steps.STAGES['public']))
    events = [tuple(map(int,row)) for row in islice(public,96)]
    require(events[0][0]==1 and p.inputs[0]==(1,'rst'),'No reset prefix')
    zeros = (1,)+(0,)*(len(p.inputs)-1)
    high = (1,)+tuple(2**w-1 for w,_ in p.inputs[1:])
    idle = tuple(int(k=='tx' and p.family=='uart_spool') for _,k in p.outputs)
    rng = Random(82014)
    source = events[1:]+[(0,)+tuple(rng.getrandbits(w) for w,_ in p.inputs[1:]) for _ in range(160)]
    seq = []
    want = []
    def append(first,items):
        fragment = [first]+items
        prediction = list(steps.predict(p,fragment))
        require(first[0] and prediction[0]==idle,'Wrong reset pins')
        seq.extend(fragment)
        want.extend(prediction)
    # Insert a reset instead of completing a transfer. Repeat with pins forced high.
    # Reset has highest priority even with a live access and a newly asserted allow.
    for i in range(1, min(48,len(events)-1)):
        for cancel in [(1,*events[i+1][1:]),high]:
            append(zeros,events[1:i+1])
            append(cancel,events[1:5])
    for _ in range(40):
        n = rng.randrange(1,18)
        pos = rng.randrange(len(source)-n)
        append(high,source[pos:pos+n])
    require(list(steps.predict(p,seq))==want,'History crossed reset in oracle')
    if p.observer:
        # Clean pins first; repeat with one nonzero error per selected cancellation.
        # The scoreboard must continue tracking the real state after a false value.
        shape = SimpleNamespace(inputs=p.inputs+p.outputs,outputs=[(1,'bad')],observer=False)
        drive = [x+y for x,y in zip(seq,want,strict=True)]
        expected = [(0,)]*len(seq)
        bits = [(j,k) for j,(w,_) in enumerate(p.outputs) for k in range(w)]
        index = 0
        for i,(x,y) in enumerate(zip(seq,want,strict=True)):
            fault = int(i>0 and x[0] and not seq[i-1][0])
            if fault:
                j,k = bits[index%len(bits)]
                index += 1
                z = list(y)
                z[j] ^= 1<<k
                y = tuple(z)
            drive.append(x+y)
            expected.append((fault,))
        require(index>0,'No observed cancellation')
        return edge_audit.separate(pack(shape,drive,expected,1))
    return edge_audit.separate(pack(p,seq,want,1))


def jobs():
    for name in sorted(catalog.CLOCKED):
        b = workbench.BANKS[name]
        for p in b.engine.design.objects():
            yield b,p,schedules(b,p)


def run(b,p,m,src,prefix):
    require(not b.engine.Grade(p).policy(src),'Unsupported RTL')
    code = ports.strip_comments(src)
    result = challenge.simulate(prefix,m,code)
    require(result['status'] in ('pass','counterexample'),'Incomplete simulation')
    return dict(bank=b.stem,task=p.name,family=p.family,observer=p.observer,
                source=fingerprint(src),rtl=fingerprint(code),length=m[2],
                bench=fingerprint(m[0]),vectors=fingerprint(m[1]),**observation(result))


def controls(prefix):
    for b,p,m in jobs():
        for k in b.engine.design.LEGAL:
            r = run(b,p,m,p.source(k),prefix)
            require(r['status']=='pass','Rejected legal implementation '+p.name)
            yield dict(r,control=k)
        if p.observer:
            # Check correct alarms on reset with an otherwise working scoreboard.
            src = p.source(b.engine.design.LEGAL[0])
            require(src.count('assign bad =')==1,'Unexpected monitor structure '+p.name)
            src = src.replace('assign bad =','assign bad = rst ? 0 :')
        else:
            # Disable in-flight resets while keeping reset during startup.
            src = p.source(b.engine.design.LEGAL[0])
            require('endmodule' in src,'Unexpected module')
            head,body = src.split(');',1)
            body = re.sub(r'\brst\b','startup_reset',body)
            src = head+');\nlogic started;\nalways_ff @(posedge clk) started <= 1;\n'+(
                "wire startup_reset = rst && (started !== 1'b1);\n")+body
        r = run(b,p,m,src,prefix)
        require(r['status']=='counterexample' and r['index']>=2 and
                set(r['actual'])<={'0','1'},'Undetected or indeterminate reset control '+p.name)
        yield dict(r,control='missed_cancel')


def recheck(rows,folder,prefix):
    objects = {p.name:(b,p,m) for b,p,m in jobs()}
    seen = set()
    for r in rows:
        if r['study_role'] not in ('development','calibration','standard') or r['task'] not in objects:
            continue
        if not r['submitted'] or r['category'] not in ('transition_mismatch','pass'):
            continue
        b,p,m = objects[r['task']]
        sub = dict(calibration='calibration',development='development',standard='formal')[r['study_role']]
        path = folder/sub/r['window']/'records.jsonl'
        doc = consume.single(x for x in read(path) if x['slot']['trial']==r['trial'])
        src = doc['submission']
        require(fingerprint(src)==r['source'] and doc['audit']['reward']==r['reward'] and
                r['trial'] not in seen,'Unbound or duplicated delivery')
        seen.add(r['trial'])
        result = run(b,p,m,src,prefix)
        yield dict(result,trial=r['trial'],reward=r['reward'],role=r['study_role'],component=r['component'])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path)
    parser.add_argument('--root',type=Path)
    parser.add_argument('--sha256')
    args = parser.parse_args()
    if args.root:
        rows = consume.rows(args.root,args.sha256,phase='V')
        results = recheck(rows,catalog.suite.ROOT,args.prefix)
    else:
        results = controls(args.prefix)
    print(freeze(args.out,results))

"""An additional, non-reward oracle over independent public stress schedules."""
from functools import lru_cache
from pathlib import Path
from random import Random
import argparse
import json

from research.phase_ii import challenge
from verification_components.rtl_interface_v1.ports import strip_comments
from . import scan_suite,pixel_suite
from .audio_suite import require,v,fingerprint
from .audio_wire import ROOT

ORIGINS = {'scan':scan_suite,'pixel':pixel_suite}


def scan(p):
    """Issue transaction scripts. Compute serial bits with a packed word."""
    rng = Random(90441)
    pick = rng.getrandbits
    live = [0,0]
    for trial in range(80):
        shifts = (0,1,2,15,16,17,33,49)[trial%8]
        ops = [0]*(trial%3)+[1]+[k for i in range(shifts) for k in ([0,2] if i%4==2 else [2])]+[3]
        abort = rng.randrange(len(ops)) if trial%7==2 else -1
        for op_index,op in enumerate(ops):
            compact = pick(1)
            span = 3 if compact else 1
            stop = rng.randrange(span) if op_index==abort else -1
            for phase in range(span):
                rst = phase==stop or (trial==0 and op_index==phase==0)
                pin,choose,data = pick(1),pick(1),pick(16)
                mask = rng.choice((0,65535,1,32768,21845,pick(16)))
                we,bank = pick(1),pick(1)
                act = op if phase+1==span else pick(2)
                valid = serial = 0
                if rst:
                    live = [0,0]
                else:
                    if phase==0:
                        bit = pin^compact
                    updates = {}
                    if phase+1==span:
                        if op==1:
                            target,word,latched = choose,live[choose],mask
                        elif op==2:
                            valid,serial = 1,word&1
                            word = (word>>1)|(bit<<15)
                        elif op==3:
                            m = latched if p.snapshot else mask
                            old = live[target]
                            new = old&~word if p.clear else word
                            updates[target] = (old&~m)|(new&m)
                    if we and (bank not in updates or p.host_wins):
                        updates[bank] = data
                    for k,value in updates.items():
                        live[k] = value
                yield (rst,compact,phase,act,pin,choose,mask,we,bank,data), (valid,serial,*live)
                if rst:
                    break
            if rst:
                break


def display(p):
    """Assign source line IDs first, then join samples by ordinal, not clock cycle."""
    rng = Random(90442)
    bits = rng.getrandbits
    for epoch in range(31):
        yield (1,bits(1),1,1,1,1,0,1,1,1,0,0),(0,0)
        n = epoch if epoch<5 else 73
        rows = [(bits(1),bits(1),bits(1),bits(1),bits(24)) for _ in range(n)]
        heads = [0]+[j for j in range(1,n) if rows[j-1][2] and not rows[j][2]]
        incidents = set()
        for i,source in enumerate(rows):
            for _ in range(rng.choice([0,0,1,2,5])):
                yield (0,0,bits(1),bits(1),bits(1),bits(1),bits(24),
                       bits(1),bits(1),bits(1),bits(1),bits(24)),(0,0)
            j = i-p.depth
            if j<0:
                yield (0,1,*source,bits(1),bits(1),bits(1),bits(1),bits(24)),(0,0)
                continue
            start = max(k for k in heads if k<=j)
            _,sv,sh,se,pixel = rows[j]
            dv,dh,de = sv^int(bits(3)==0),sh^int(bits(2)==0),se^int(bits(2)==0)
            known = int(bits(2)!=0)
            data = pixel^rng.choice([0,0,1,1<<16,1<<23,bits(24)])
            width = 24 if not p.adaptive or rows[start][0] else 16
            faults = {k for k,bad in enumerate([
                se and de and data%(1<<width)!=pixel%(1<<width),de!=se,
                not known or (dv,dh)!=(sv,sh)]) if bad}
            now = {(start,k if p.per_kind else -1) for k in faults}
            yield (0,1,*source,known,dv,dh,de,data),(sum(1<<k for k in faults),int(bool(now-incidents)))
            incidents.update(now)


@lru_cache(maxsize=16)
def material(label,p):
    if label=='scan':
        schedule = scan(p)
        widths = (1,1,2,2,1,1,16,1,1,16,1,1,16,16)
        monitor = 'scan.sv'
    else:
        require(label=='pixel','Unknown origin')
        schedule = display(p)
        widths = (1,1,1,1,1,1,24,1,1,1,1,24,3,1)
        monitor = 'monitor.sv'
    rows = []
    for args,want in schedule:
        rows.append(''.join(format(a,f'0{w}b') for a,w in zip(args+want,widths,strict=True)))
    require(all(len(r)==sum(widths) for r in rows),'Packing')
    # Only reuse the port harness. Compare on a later settled sample.
    path = Path(ORIGINS[label].c.__file__).with_name(monitor)
    tb = path.read_text().replace('N_ROWS',str(len(rows))).replace('#2;','#4;').replace('#3 clk=0;','#1 clk=0;')
    return tb,'\n'.join(rows)+'\n',len(rows)


def check(prefix,cohorts=()):
    records = []
    def run(label,p,source,kind,ids):
        lib = ORIGINS[label]
        require(not lib.check.policy(source),
                'Outside execution profile')
        tb,rows,n = material(label,p)
        result = challenge.simulate(prefix,(tb,rows,n),strip_comments(source))
        require(result['status'] in ('pass','counterexample'),'Indeterminate review')
        if kind!='candidate':
            require((result['status']=='pass')==(kind in lib.c.LEGAL),f'{p.name} {kind} {result}')
        records.append(dict(source=fingerprint(source),task=p.name,stimulus=fingerprint(rows),
                            bench=fingerprint(tb),length=n,kind=kind,trials=ids,**result))
    for label,lib in ORIGINS.items():
        for p in lib.inventory().values():
            for code in lib.c.LEGAL+lib.c.FAULTS:
                run(label,p,p.program(code),code,[])
    groups = {}
    for cohort in cohorts:
        label = cohort.split('-')[0]
        file = ROOT/(cohort+'.jsonl')
        require(v.sha(file)==v.read(file.with_suffix('.json'))['records'],'Altered stream')
        for r in map(json.loads,file.read_text().splitlines()):
            if r['audit']['reward']==1:
                key = label,r['slot']['task'],r['audit']['source']
                require(r['terminal']['reward']==1 and fingerprint(r['submission'])==key[2],'Wrong delivery')
                groups.setdefault(key,(r['submission'],[]))[1].append(r['slot']['trial'])
    for (label,k,_),(source,ids) in groups.items():
        run(label,ORIGINS[label].inventory()[k],source,'candidate',ids)
    return records


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('cohorts',nargs='*')
    args = cli.parse_args()
    print(json.dumps(check(args.prefix,args.cohorts),indent=2))

"""Independent time-indexed burst review. Never mutate a frozen trial."""
from functools import lru_cache
from pathlib import Path
from random import Random
import argparse
import json

from research.phase_ii import challenge
from verification_components.rtl_interface_v1.ports import strip_comments
from . import burst_suite as a
from .audio_suite import require,fingerprint,v
from .audio_wire import ROOT


def schedule():
    """Retarget bursts immediately, overwrite on the snapshot edge and read after long stalls."""
    rng = Random(246077)
    b = rng.getrandbits
    for bank in range(2):
        for mask in range(16):
            data = b(32)
            yield (1,1,1,1,bank,1,0,0,1,bank,1,0)
            yield (0,0,0,1,bank,1,0,0,1,bank,1,0)
            for j in range(4):
                yield (0,0,0,0,1-bank,1,data^j,0,0,0,1,0)
            yield (0,0,0,1,bank,1,0,0,0,1-bank,1,0)
            for j in range(4):
                yield (0,0,0,0,1-bank,1,~(data^j)&0xffffffff,mask,int(j==mask%4),bank,0,0)
            for j in range(23):
                yield (0,0,b(1),0,b(1),b(1),b(32),b(4),0,b(1),0,b(32))
            for j in range(4):
                yield (0,0,int(j==mask%4),0,b(1),0,0,0,0,b(1),1,data^j)
    for _ in range(5000):
        yield (int(not b(7)),int(not b(6)),b(1),int(not b(3)),b(1),b(1),b(32),b(4),
               int(not b(3)),b(1),b(1),b(32))


def historian(p,rows):
    """Find commands and count their subsequent enables, looking backward in a complete log."""
    writes = []
    events = []
    commands = {3:None,8:None}

    def channel(i,command,valid):
        if events[i][command]:
            commands[command] = i
        start = commands[command]
        if start is None:
            return 0,None
        count = sum(row[valid] for row in events[start+1:i+1])
        beat = (start,count-1) if start<i and events[i][valid] and count<=4 else None
        return int(count<4),beat

    seen = 0
    for i,row in enumerate(rows):
        events.append(row)
        reset,flush,clear,_,_,_,data,mask,_,_,_,rd = row
        if reset or flush:
            if reset or p.forget:
                writes = []
            commands = {3:None,8:None}
            seen = 0
            yield (0,0,0,0,0)
            continue
        writing,commit = channel(i,3,5)
        reading,read = channel(i,8,10)
        if commit:
            start,j = commit
            writes.append((i,events[start][4],j,data.to_bytes(4,'little'),mask))
        known = diff = 0
        if read:
            start,j = read
            for lane,value in enumerate(rd.to_bytes(4,'little')):
                for time,dest,k,bytes_,skip in reversed(writes):
                    if time>=start+int(p.bypass) or dest!=events[start][9] or k!=j or skip>>lane&1:
                        continue
                    known |= 1<<lane
                    diff |= int(value!=bytes_[lane])<<lane
                    break
        seen = int((seen and not clear) or (diff and not (clear and p.dominant)))
        yield (writing,reading,known,diff,seen)


@lru_cache(maxsize=8)
def material(p):
    rows = list(schedule())
    answers = historian(p,rows)
    widths = (1,1,1,1,1,1,32,4,1,1,1,32,1,1,4,4,1)
    lines = [''.join(format(x,f'0{w}b') for x,w in zip(row+obs,widths,strict=True))
             for row,obs in zip(rows,answers,strict=True)]
    require(all(len(line)==88 for line in lines),'Row width drift')
    tb = Path(a.c.__file__).with_name('monitor.sv').read_text()
    tb = tb.replace('N_ROWS',str(len(rows))).replace('#2;','#4;').replace('#3 clk=0;','#1 clk=0;')
    return tb,'\n'.join(lines)+'\n',len(rows)


def run(iv,include=False):
    def simulate(p,name,code,trials):
        require(not a.check.policy(code),'Outside module profile')
        tb,vec,n = material(p)
        r = challenge.simulate(iv,(tb,vec,n),strip_comments(code))
        require(r['status'] in ('pass','counterexample'),'No judgment')
        if not trials:
            require((r['status']=='pass')==(name in a.c.LEGAL),f'Unexpected {p.name} {name}')
        return dict(task=p.name,source=fingerprint(code),case=name,trials=trials,
                    bench=fingerprint(tb),schedule=fingerprint(vec),count=n,**r)
    for p in a.inventory().values():
        for name in a.c.LEGAL+a.c.FAULTS:
            yield simulate(p,name,p.program(name),[])
    if include:
        file = ROOT/'burst-scope.jsonl'
        require(v.sha(file)==v.read(file.with_suffix('.json'))['records'],'Changed transcript')
        cases = {}
        for d in map(json.loads,file.read_text().splitlines()):
            if d['audit']['reward']==1:
                slot = d['slot']
                code = d['submission']
                require(fingerprint(code)==d['audit']['source'] and d['terminal']['reward']==1,'Drift')
                cases.setdefault((slot['task'],code),[]).append(slot['trial'])
        for (task,code),hits in cases.items():
            yield simulate(a.inventory()[task],'submission',code,hits)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('--include',action='store_true')
    args = cli.parse_args()
    print(json.dumps(list(run(args.prefix,args.include)),indent=2))

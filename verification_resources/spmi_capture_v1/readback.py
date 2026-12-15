"""Recover accepted extended byte transfers from two monitors and counted falling edges."""
from bisect import bisect_left
from collections import Counter
import re

from task_families.diagnostics_v3.pool import ROOT, require, sha
from task_families.serial_assertions_v1.captures import SP, check, token



def observations(path):
    log = (path/'simulation.log').read_text()
    for label in ('ERROR','FATAL'):
        require(re.findall('^UVM_'+label+'.*$',log,re.M)==['UVM_'+label+' :    0'],'UVM summary')
    require(not re.search('^(?:Error-|Fatal)',log,re.M),'Invalid run')
    edges = [(int(t),v) for t,v in re.findall(r'^PB_DOWN (\d+) (.)$',log,re.M)]
    times = [t for t,_ in edges]
    require(times and times==sorted(set(times)), 'Duplicate wire time')
    sides = {'TX':{},'RX':{}}
    monitors = {}
    for f in path.glob('*.transaction_trace'):
        for line in f.read_text().splitlines():
            if 'EXTENDED_REGISTER_' not in line:
                continue
            b,e,side,cmd,mode,target,_,ack,addr,count,body = [x.strip() for x in line.strip('|').split('|')]
            require(mode in ('EXTENDED_REGISTER_READ','EXTENDED_REGISTER_WRITE') and ack=='1'
                    and side in sides, 'Unexpected activity')
            size = int(count)
            read = mode=='EXTENDED_REGISTER_READ'
            command = int(cmd[1:],16)
            data = tuple(int(v,16) for v in re.findall("'h([a-f0-9]+)",body))
            start = int(addr.split(', ')[-1].split('(')[0][1:],16)
            require(1<=size<=16 and len(data)==size and start+size<=256 and int(b)<int(e)
                    and command == (32 if read else 0)+size-1,
                    'Command length, wrapping or monitor pairing')
            end = int(e)
            entry = (int(b),read,int(target[1:],16),command,start,data)
            # In broadcast observation mode several monitors report one physical
            # transfer. Require identical summaries, at most one per observer,
            # a unique sender and a slave observation. Never multiply events.
            if side=='RX':
                reports = monitors.setdefault(end,set())
                require(f.name not in reports and sides[side].get(end,entry)==entry, 'Conflicting observers')
                reports.add(f.name)
            else:
                require(end not in sides[side], 'Duplicate TX')
            sides[side][end] = entry
    require(sides['TX'].keys()==sides['RX'].keys(), 'Incomplete monitor pairing')
    require(monitors and all(any('slave_' in f for f in reports) for reports in monitors.values()),
            'Missing slave observation')
    events = []
    last = 0
    for end,(begin,read,device,cmd,base,data) in sorted(sides['RX'].items()):
        tx = sides['TX'][end]
        require(tx[1:]==(read,device,cmd,base,data),'Monitor disagreement')
        stop = bisect_left(times,end)
        start = stop - (24 if read else 25) - 9*len(data)
        require(start>=last and start<stop and times[start]>=max(begin,tx[0]), 'Clock window')
        last = stop
        bits = ''.join(v for _,v in edges[start:stop])
        require(set(bits)<={'0','1'}, 'Indeterminate bits')
        if read:
            require(bits[22]==bits[-1]=='0','Read boundary')
            payload = bits[23:-1]
        else:
            require(bits[-3:]=='010','Write boundary')
            payload = bits[22:-3]
        fields = [bits[:13],bits[13:22]]+[payload[i:i+9] for i in range(0,len(payload),9)]
        require(all(s.count('1')%2 for s in fields) and
                [int(s[:-1],2) for s in fields]==[device*256+cmd,base,*data], 'Pin or parity mismatch')
        events.append((read,device,base,data))
    require(any(not r for r,*_ in events),'Missing writes')
    return events


def ledger(events):
    # Key by target and effective address. No power-on value is assumed.
    state = {}
    stats = Counter()
    rows = []
    for reading,device,base,payload in events:
        stats['reads' if reading else 'writes'] += 1
        for offset,value in enumerate(payload):
            key = (device,base+offset)
            previous = state.get(key)
            if reading:
                if previous is None:
                    stats['unknown'] += 1
                else:
                    require(previous==value,'Known read mismatch')
                    stats['known'] += 1
                    stats['nonzero_offset'] += int(offset>0)
            else:
                stats['overwrites'] += int(previous is not None)
                state[key] = value
                stats['written'] += 1
            rows.append((int(reading),device,base,offset,value,previous))
    stats['targets'] = len({t for _,t,_,_ in events})
    require(stats['targets']>=2 and min(stats[k] for k in ('known','unknown','nonzero_offset','overwrites'))>0,
            'Insufficient activity')
    return rows,dict(stats)


def acquire(folder):
    root,run = check(folder,'verification_resources.spmi_capture_v1.job',
                     ['environment/durable_job.py',SP+'job.py','pins.sv','config.json'])
    require(sha(root/'pins.sv')==sha(ROOT/SP/'pins.sv'),'Different monitor')
    rows, counts = ledger(observations(root/'grade'))
    return rows,dict(run, **counts, ledger_sha256=token(rows))

"""Matched post hoc replays of two exact offset-bridge submissions on fresh synthetic writes."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from research.cross_model_word import ROOT, dump, read, sha, require, exchange

BENCH=Path(__file__).with_suffix('.sv')
BASE=0x1fff0
LIMIT=0x2000c
OFFSETS=(-4,0,4,16,24,28,32)
SOURCES={
    'deepseek':'d2eed167319a9654107941735b0598c3add883a89cf9ed7cbf7662c1f6d74e36',
    'qwen':'14b6e5fccb5a6a10d16400ed7f82ed49e150401f788c3aecf17887694165541d',
}


def changes(provider):
    trial=provider+'-067aa831e39bbfb5c6bd-01'
    row=read(ROOT/'training'/(trial+'.json'))
    info=exchange.analyze(row)
    src=row['submission']
    require(info['trial']==trial and info['submitted'] and info['reward']==0 and
            info['category']=='transaction_functional_error' and
            info['source']==sha256(src.encode()).hexdigest()==SOURCES[provider],
            'Wrong submitted file')
    if provider=='deepseek':
        a,b="4'b0001 << haddr[1:0]","hwdata & (32'h000000ff << (8*addr_q[1:0]))"
        x,y="4'b1111","hwdata"
        require(src.count(a)==3 and src.count(b)==1,'Unexpected lane logic')
        keys=('strobe','payload')
    else:
        a,b="pwdata    = wdata_q;","SIZE = 32'h0002_000c;"
        x,y="pwdata = (state == S_SETUP) ? hwdata : wdata_q;","SIZE = 32'd28;"
        require(src.count(a)==src.count(b)==1,'Unexpected aperture or timing')
        keys=('setup','size')
    return {'submission':src, keys[0]:src.replace(a,x), keys[1]:src.replace(b,y),
            'combined':src.replace(a,x).replace(b,y)}


def check(text,address):
    rows=[s.split()[1:] for s in text.splitlines() if s.startswith('WINDOW ')]
    require(len(rows)==11 and all(len(r)==10 for r in rows) and rows[0][:5]==list('11000'),
            'Missing address acceptance')
    events=[i for i,r in enumerate(rows) if r[3]=='1']
    errors=[i for i,r in enumerate(rows) if r[2]=='1']
    issues=[]
    if BASE<=address<LIMIT:
        require(events and all(r[2]=='0' for r in rows),'Missing write or error on valid input')
        require(events==list(range(events[0],6)) and events[0] in (1,2)
                and all(rows[i][3:7]==['1',str(int(i!=events[0])),str(int(i==5)),'1'] for i in events)
                and all(r[1]=='0' for r in rows[1:6]) and rows[6][1]=='1','Unexpected write sequence')
        if any(int(rows[i][7],16)!=address-BASE for i in events):
            issues.append('local_address')
        if any(rows[i][8]!='f' for i in events):
            issues.append('strobes')
        if rows[events[0]][9]!='12ab34cd':
            issues.append('setup_data')
        if any(rows[i][9]!='12ab34cd' for i in events[1:]):
            issues.append('access_data')
    else:
        if events:
            issues.append('outside_transfer')
        if not (len(errors)==2 and errors[1]==errors[0]+1 and [rows[i][1] for i in errors]==['0','1']):
            issues.append('missing_error')
    return dict(address=address,selected=events,error_edges=errors,issues=issues,
                bus=[rows[i][7:10] for i in events],edges_sha256=exchange.digest(rows))


def collect(compiler,runtime):
    results={}
    for provider in SOURCES:
        results[provider]={}
        for key,src in changes(provider).items():
            with TemporaryDirectory() as tmp:
                d=Path(tmp)
                rtl=d/'bridge.sv'
                rtl.write_text(src)
                subprocess.run([*compiler,'-g2012','-s','boundary_probe','-o',d/'image',rtl,BENCH],
                               timeout=15,capture_output=True,check=True)
                cases=[]
                for offset in OFFSETS:
                    address=BASE+offset
                    result=subprocess.run([*runtime,d/'image','+addr=%08x'%address],
                                          capture_output=True,text=True,timeout=5,check=True)
                    cases.append(check(result.stdout,address))
                results[provider][key]=dict(author='model' if key=='submission' else 'researcher',
                                            source=sha(rtl),cases=cases,passed=sum(not r['issues'] for r in cases))
    return dict(schema='observed-window-writes-v1',bench=sha(BENCH),observer=sha(__file__),
                model_calls=0,results=results)


if __name__=='__main__':
    import sys
    dump(Path(sys.argv[1]),collect(['iverilog'],['vvp']))

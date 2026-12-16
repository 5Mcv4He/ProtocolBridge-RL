"""Isolate data phase and lane-selection failures on two fixed, publicly tested RTL edits."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from research.cross_model_checkpoint import HOME,dump,read,sha
from research.cross_model_v1 import exchange
from research.cross_model_v1.transport import require

ROOT=HOME/'paired-study'
BENCH=Path(__file__).with_suffix('.sv')
STARTS={
    'deepseek-04f34f8e3580cba58810-01':(0xffff0000,'5c358a7b0aee2bb643a74077e72dbefadab7cd0ed8349c61e91b8595d84955c3'),
    'deepseek-067aa831e39bbfb5c6bd-01':(0x1fff0,'cb28453884ec69a04e00d99d1e918851c84bd9695f2c5c82217f7b775f4a7a21')}
VALUES=(0,0xcd,0x12ab34cd,0xff00ff00)


def original(trial):
    row=read(ROOT/'training'/(trial+'.json'))
    exchange.replay(row)
    _,h=STARTS[trial]
    test=row['trace'][5]
    require(row['trial']==trial and test['executed'] and test['action']['tool']=='test'
            and test['observation']['source_sha256']==h
            and row['public']['public-06']['source_sha256']==h
            and row['public']['public-06']['category']=='transaction_functional_error'
            and row['public']['public-06']['reward']==0,'Missing failure')
    edit=[e for e in row['trace'][:5] if e['executed'] and e['action']['tool']=='edit'][-1]
    src=edit['action']['content']
    require(sha256(src.encode()).hexdigest()==h,'Wrong tested edit')
    return src


def variants(trial):
    src=original(trial)
    if STARTS[trial][0]==0xffff0000:
        old='pwdata    = data_q;'
        require(src.count(old)==1,'Unexpected data path')
        return {'model':src,'setup_forward':src.replace(old,'pwdata = (state == S_SETUP) ? hwdata : data_q;')}
    select="4'b0001 << haddr[1:0]"
    truncate="hwdata & (32'h000000ff << (8*addr_q[1:0]))"
    require(src.count(select)==3 and src.count(truncate)==1,'Unexpected byte masking')
    return {label:src.replace(select,"4'b1111" if s else select).replace(truncate,'hwdata' if d else truncate)
            for label,s,d in [('model',0,0),('strobe',1,0),('payload',0,1),('both',1,1)]}


def observe(text,value,waits):
    rows=[s.split()[1:] for s in text.splitlines() if s.startswith('WORD ')]
    require(rows and all(len(row)==10 for row in rows) and rows[0][:5]==['1','1','0','0','0'],
            'No real acceptance')
    positions=[i for i,r in enumerate(rows) if r[3]=='1']
    require(len(positions)==waits+2 and positions==list(range(positions[0],positions[-1]+1))
            and rows[positions[-1]+1][1:5]==['1','0','0','0'],'Missing APB activity or retirement')
    selected=[rows[i] for i in positions]
    require(all(r[1:8]==['0','0','1',str(int(i>0)),str(int(i==waits+1)),'1','00000004']
                for i,r in enumerate(selected)),'Wrong timing or address')
    strobes=[int(r[8],16) for r in selected]
    payload=[int(r[9],16) for r in selected]
    return dict(data=value,waits=waits,setup=positions[0],strobes=strobes,payload=payload,
                full_word=all(v==15 for v in strobes),correct_data=all(v==value for v in payload),
                stable=len(set(zip(strobes,payload)))==1)


def collect(compiler,runtime):
    out={}
    for trial,(base,h) in STARTS.items():
        out[trial]={}
        for label,source in variants(trial).items():
            with TemporaryDirectory() as temp:
                d=Path(temp)
                src=d/'bridge.sv'
                src.write_text(source)
                subprocess.run([*compiler,'-g2012','-s','word_probe','-o',d/'image',src,BENCH],
                               stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15,check=True)
                rows=[]
                for value in VALUES:
                    for waits in (0,2):
                        r=subprocess.run([*runtime,d/'image','+addr=%08x'%(base+4),
                                          '+data=%08x'%value,'+waits=%d'%waits],
                                          capture_output=True,text=True,check=True,timeout=5)
                        rows.append(observe(r.stdout,value,waits))
                out[trial][label]=dict(source=sha(src),author='model' if label=='model' else 'researcher',
                                       cases=rows,passed=sum(x['correct_data'] and x['full_word'] for x in rows))
    return dict(schema='ahb-word-write-observer-v1',bench=sha(BENCH),observer=sha(__file__),
                simulations=48,compiles=6,model_starts=0,results=out)


if __name__=='__main__':
    import sys
    dump(Path(sys.argv[1]),collect(['iverilog'],['vvp']))

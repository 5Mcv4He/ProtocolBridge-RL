"""Fresh external-pin replay of matched RFFE submissions and generated controls."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_word import ROOT, dump, read, sha, require, exchange
from task_families.rffe_register_v1.generate import controls, rtl

BENCH=Path(__file__).with_suffix('.sv')
SOURCES={
    'deepseek':'88ffb9d0c0a491d4f1c632757185e8273b4408e7ce446033f3e985e733e3cddd',
    'qwen':'acd683f13959387d2d7567ea904530fe13327814f40fcaddd255193aef43fda4',
}
ADDRESS=(1,1,14,0,1)


def submitted(provider):
    trial=provider+'-0689fce147361adc21ce-01'
    row=read(ROOT/'training'/(trial+'.json'))
    info=exchange.analyze(row)
    src=row['submission']
    require(info['trial']==trial and info['submitted'] and info['reward']==0 and
            info['category']=='transaction_mismatch' and
            info['source']==sha256(src.encode()).hexdigest()==SOURCES[provider],
            'RFFE submission identity mismatch')
    return src


def expected(mode):
    """Independent explicit readbacks after reset, two separate writes, alias probe, reset."""
    words={'rw':[0,181,105,0,0], 'w1c':[255,74,150,255,255]}[mode]
    for word in words:
        data=format(word,'08b')
        yield data+str(int(data.count('1')%2==0))+'0z'


def parse(text):
    rows=[line.split() for line in text.splitlines() if line.startswith(('PIN ','DONE '))]
    require(len(rows)==56 and len(rows[-1])==2 and rows[-1][0]=='DONE','Incomplete read activity')
    clashes=int(rows[-1][1])
    require(clashes>=0,'Invalid bus ownership count')
    frames=[]
    for i,address in enumerate(ADDRESS):
        samples=[]
        for j in range(11):
            key,addr,idx,oe,line=rows[11*i+j]
            require((key,int(addr),int(idx))==('PIN',address,j) and oe in ('0','1','x','z')
                    and line in ('0','1','x','z'),'Malformed pin sample')
            require(oe not in ('0','1') or (oe=='0')==(line=='z'),'Pin drive mismatch')
            samples.append(line if oe in ('0','1') else 'x')
        frames.append(''.join(samples))
    return frames,clashes


def mismatches(frame,target):
    require(len(frame)==len(target)==11,'Incomplete frame')
    return [label for start,end,label in ((0,8,'data'),(8,9,'parity'),(9,10,'park'),(10,11,'release'))
            if frame[start:end]!=target[start:end]]


def run(src,compiler,runtime):
    with TemporaryDirectory() as tmp:
        p=Path(tmp)
        (p/'dut.sv').write_text(src)
        subprocess.run([*compiler,'-g2012','-s','tb','-o','sim','dut.sv',BENCH.resolve()],
                       cwd=p,check=True,timeout=15,capture_output=True)
        proc=subprocess.run([*runtime,'sim'],cwd=p,capture_output=True,text=True,check=True,timeout=15)
        return parse(proc.stdout)


def collect(compiler,runtime):
    result={}
    for mode in ('rw','w1c'):
        designs={'shift':rtl(mode),'indexed':rtl(mode,True),**controls(mode)}
        if mode=='rw':
            designs.update({k:submitted(k) for k in SOURCES})
        result[mode]={}
        for name,src in designs.items():
            frames,clashes=run(src,compiler,runtime)
            failures=[mismatches(f,t) for f,t in zip(frames,expected(mode))]
            require((not any(failures) and clashes==0)==(name in ('shift','indexed')),
                    'Unexpected control '+mode+'/'+name)
            result[mode][name]=dict(source=sha256(src.encode()).hexdigest(),
                                    frames=frames,failed_checks=failures,master_contention_ticks=clashes)
    return dict(schema='rffe-sampled-response-v1',bench=sha(BENCH),observer=sha(Path(__file__)),
                model_calls=0,reads=list(ADDRESS),samples=result)


if __name__=='__main__':
    import sys
    dump(Path(sys.argv[1]),collect(['iverilog'],['vvp']))

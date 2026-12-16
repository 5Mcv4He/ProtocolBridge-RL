"""Matched writes on actual paired submissions. No private test schedules or new rewards."""
from hashlib import sha256
from itertools import product
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_checkpoint import HOME,dump,sha,read,require
from research.cross_model_v1 import exchange

ROOT=HOME/'paired-study'
KEY='38dad3774f4a2d6e6460-01'
BENCH=Path(__file__).with_suffix('.sv')
OUT=ROOT/'word-phase.json'
DIGESTS=('c5e6dc3f5b35584a6f265d8905bf9403679d86652f9d94fde405ba525ea72d22',
         'cc052bf1b869f1ed6a7edda07172e66b5217c08bbbf038a0a428c785e239a3fd',
         '3e2229b8a768e88b2a5dc6ea0b28e516b3540f0fa2aa05dd48efa08ecdbf6400')
DIMENSIONS=('address','data','ready','size')
INPUTS=((0x100,2),(0x104,2),(0x108,2),(0x11c,2),(0x120,2),(0x104,0),(0x108,1))


def sources():
    ds,qw=[read(ROOT/'training'/f'{p}-{KEY}.json') for p in ('deepseek','qwen')]
    for d in (ds,qw):
        require(exchange.analyze(d)['submitted'] and d['initial']==ds['initial']
                and 'Aperture: [0x00000104, 0x120)' in d['initial']['spec.md'],'Unmatched conditions')
    old,=[r['action']['content'] for r in qw['trace'] if r['executed'] and
          r['action_index']==7 and r['action']['tool']=='edit']
    src=ds['submission']
    require(tuple(sha256(v.encode()).hexdigest() for v in (src,old,qw['submission']))==DIGESTS
            and qw['public']['public-08']['source_sha256']==DIGESTS[1]
            and qw['public']['public-08']['reward']==0 and qw['terminal']['reward']==1
            and ds['terminal']['reward']==0,'Changed submissions or public record')
    yield 'qwen_tested',old
    yield 'qwen_submitted',qw['submission']
    for bits in product((0,1),repeat=4):
        a,d,r,s=bits
        text=src
        if a:
            text=text.replace("{haddr[31:2], 2'b00}","(haddr - BASE)")
        if d:
            text=text.replace('wdata_r  <= hwdata;','').replace('SETUP: state <= ACCESS;',
                'SETUP: begin wdata_r <= hwdata; state <= ACCESS; end').replace(
                'pwdata = wdata_r;', 'pwdata = hwdata;',1)
        if r:
            text=text.replace("hreadyout = 1'b1;","hreadyout = (state == IDLE);")
        if s:
            text=text.replace("(hsize <= 3'd2)","(hsize == 3'd2)")
        yield ''.join(map(str,bits)),text


def check(text,addr,size,ready):
    lines=[s.split() for s in text.splitlines() if s.startswith('A ')]
    require([int(v[1]) for v in lines]==list(range(35)) and text.splitlines().count('A_DONE')==1
            and all(len(v)==12 and v[6]==str(int(i>=ready)) for i,v in enumerate(lines))
            and lines[0][2:6]==list('1000'),'Missing drive or acceptance')
    selected=[i for i,v in enumerate(lines) if v[4]=='1']
    done=next((i for i,v in enumerate(lines) if i and v[2]=='1'),None)
    errors=[i for i,v in enumerate(lines) if v[3]=='1']
    issues=[]
    if done is None or done>32:
        issues.append('timeout')
    if size!=2 or not 0x104<=addr<0x120:
        if done is None or selected or len(errors)!=2 or errors!=[done-1,done] or lines[done-1][2]!='0':
            issues.append('size' if size!=2 else 'range')
    else:
        require(selected,'Mapped transfer absent')
        first=selected[0]
        finish=max(first+1,ready)
        require(not errors and selected==list(range(first,finish+1)) and
                all(lines[i][5]==str(int(i!=first)) and lines[i][7]=='1'
                    and lines[i][9]=='f' and lines[i][11]=='0' for i in selected),
                'Unexpected APB shape')
        if any(lines[i][8]!=f'{addr-0x104:08x}' for i in selected):
            issues.append('address')
        if any(lines[i][10]!='12ab34cd' for i in selected):
            issues.append('data')
        if done is not None and done<finish:
            issues.append('ready')
    return dict(address=addr,size=size,ready=ready,completion=done,selected=selected,errors=errors,
                values=[lines[i][8:11] for i in selected],issues=issues,trace=exchange.digest(lines))


def build(compiler,runtime):
    results={}
    for label,src in sources():
        with TemporaryDirectory() as tmp:
            file=Path(tmp)/'bridge.sv'
            file.write_text(src)
            subprocess.run([*compiler,'-g2012','-s','word_phase','-o','sim',file,BENCH.resolve()],
                           cwd=tmp,capture_output=True,check=True,timeout=20)
            cases=[]
            for (addr,size),ready in product(INPUTS,(1,5)):
                output=subprocess.run([*runtime,'sim',f'+addr={addr:x}',f'+size={size}',f'+ready={ready}'],
                    cwd=tmp,capture_output=True,text=True,timeout=10,check=True)
                cases.append(check(output.stdout,addr,size,ready))
            results[label]=dict(source=sha(file),cases=cases)
    return dict(schema='word-write-timing-v1',checker=sha(__file__),bench=sha(BENCH),results=results,
                choices=list(DIMENSIONS),new_model_calls=0)


def verify(data):
    rows=data['results']
    require(data['bench']==sha(BENCH) and data['checker']==sha(__file__) and len(rows)==18
            and len({v['source'] for v in rows.values()})==18,'Changed sweep')
    for label,text in sources():
        r=rows[label]
        require(r['source']==sha256(text.encode()).hexdigest() and
                [(x['address'],x['size'],x['ready']) for x in r['cases']]==
                [(a,s,t) for (a,s),t in product(INPUTS,(1,5))],'Changed stimulus')
        found={k for x in r['cases'] for k in x['issues']}
        expected={'data'} if label=='qwen_tested' else set() if label=='qwen_submitted' else {
            k for k,bit in zip(DIMENSIONS,label) if bit=='0'}
        require(found==expected,'Unexpected fault combination')
    return dict(compiled=len(rows),runs=sum(len(r['cases']) for r in rows.values()))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate',action='store_true')
    data=read(OUT)
    if parser.parse_args().simulate:
        require(build(['iverilog'],['vvp'])==data,'New results differ')
    print(verify(data))

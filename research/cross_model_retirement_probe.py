"""Offline pin challenge of the first public composed-bridge failures. No reward assignment."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_checkpoint import HOME, read, sha, require
from research.cross_model_v1 import exchange
from research.cross_model_v1.material import package, COMPOSED

ROOT = HOME/'paired-study'
OUT = ROOT/'response-probe.json'
TASK = 'x2p_composed_shifted_v2'
KEY = '4ccd8d2bfd11069e05b7'
BASES = (0x10004,0x8004000c,0x50008)
BENCH = """
module tb;
bit clk=0, rst_n=0;
always #5 clk=~clk;
bit s_awvalid, s_wvalid, s_arvalid, s_bready, s_rready;
bit [31:0] s_awaddr, s_araddr, s_wdata;
bit [3:0] s_wstrb;
wire s_awready, s_wready, s_arready, s_rvalid, s_bvalid;
wire [1:0] s_rresp, s_bresp;
wire [31:0] s_rdata, paddr, pwdata;
wire [3:0] pstrb;
wire [2:0] pprot, psel;
wire penable,pwrite;
bit [95:0] prdata;
bit [2:0] pready,pslverr;
bridge dut(.*);
integer i,j,k,n;
reg [31:0] addr;
initial begin
 for(i=0;i<4;i=i+1) for(j=0;j<2;j=j+1) begin
   @(negedge clk);
   rst_n=0; s_awvalid=0; s_wvalid=0; s_arvalid=0; s_bready=0; s_rready=0;
   pready=0; pslverr=0; prdata=0;
   repeat(3) @(negedge clk);
   case(i)
    0: addr=32'h10008;
    1: addr=32'h80040010;
    2: addr=32'h5000c;
    3: addr=0;
   endcase
   rst_n=1;
   s_awaddr=addr; s_araddr=addr; s_wdata=32'h12345678; s_wstrb=15;
   s_arvalid=!j; s_awvalid=j; s_wvalid=j;
   for(k=0;k<10;k=k+1) begin
     // Only the selected target is stalled. Its response is an error.
     pready=(i<3 && k<5) ? (7 ^ (1<<i)) : 7;
     pslverr=(i<3 && k==5) ? (1<<i) : 0;
     prdata={32'h33333333,32'h22222222,32'h11111111};
     s_bready=(k==8);s_rready=(k==8);
     @(posedge clk);
     $display("S %0d %0d %0d %b %b %b %b %b %b %b %b %b %b %h %h",i,j,k,
       s_arvalid&&s_arready,s_awvalid&&s_awready,s_wvalid&&s_wready,
       psel,penable,pwrite,s_rvalid,s_bvalid,s_rresp,s_bresp,paddr,s_rdata);
     n={s_arvalid&&s_arready,s_awvalid&&s_awready,s_wvalid&&s_wready};
     @(negedge clk);
     if(n&4) s_arvalid=0;
     if(n&2) s_awvalid=0;
     if(n&1) s_wvalid=0;
   end
 end
 $display("DONE"); $finish;
end
endmodule
"""


def classify(rows,target,write):
    require(len(rows)==10,'Incomplete run')
    mapped = target<len(BASES)
    hits = [0,1,1] if write else [1,0,0]
    for k,line in enumerate(rows):
        t,w,i,*pins=line.split()
        require((int(t),int(w),int(i))==(target,write,k) and len(pins)==12,'Wrong observation')
        ar,aw,wd,sel,en,direction,rv,bv,rr,br,addr,rdata=pins
        if [ar,aw,wd]!=list(map(str,hits if k==0 else (0,0,0))):
            return k,'acceptance'
        if rv not in ('0','1') or bv not in ('0','1'):
            return k,'unknown_valid'
        if (rv,bv) not in [('0','0'),('0','1') if write else ('1','0')]:
            return k,'response_owner'
        response = '1' in (rv,bv)
        active = mapped and 2<=k<=5
        mask = 1<<target if active else 0
        if sel!=f'{mask:03b}' or en!=str(int(active and k>2)):
            return k,'selection'
        if active and (direction!=str(write) or addr!='00000004'):
            return k,'payload'
        if response and k<(6 if mapped else 2):
            return k,'premature'
        if response!=((6 if mapped else 2)<=k<=8):
            return k,'lifetime'
        if response and (br if write else rr)!=('10' if mapped else '11'):
            return k,'response_code'
        if response and not write and rdata!=(str(target+1)*8 if mapped else '00000000'):
            return k,'read_data'
    return None,'pass'


def simulate(source, compiler, runtime):
    with TemporaryDirectory() as d:
        p=Path(d)
        (p/'tb.sv').write_text(BENCH)
        (p/'bridge.sv').write_bytes(source)
        result=subprocess.run([*compiler,'-g2012','-s','tb','-o','test','bridge.sv','tb.sv'],
                              cwd=p,timeout=15,capture_output=True)
        require(result.returncode==0,'Compile failure, no functional result')
        proc=subprocess.run([*runtime,'test'],cwd=p,timeout=15,capture_output=True,check=True,text=True)
        require(not proc.stderr and proc.stdout.splitlines().count('DONE')==1,'Incomplete run')
        lines=[line[2:] for line in proc.stdout.splitlines() if line.startswith('S ')]
        return summarize(source,lines)


def summarize(source,lines):
    require(len(lines)==80,'Incomplete pin sample')
    results={}
    for n in range(8):
        t,w=divmod(n,2)
        cycle,reason=classify(lines[n*10:n*10+10],t,w)
        results[f'{t}:{"W" if w else "R"}']=dict(cycle=cycle,reason=reason)
    return dict(source=sha256(source).hexdigest(),lines=lines,results=results)


def initial_failure(row):
    exchange.analyze(row)
    require(row['task']['task_id']==TASK,'Wrong composition')
    data=row['initial'][row['task']['deliverable']]
    for e in row['trace']:
        if not e['executed']:
            continue
        if e['action']['tool']=='edit':
            data=e['action']['content']
        if e['action']['tool']=='test':
            receipt=row['public'][f"public-{e['action_index']:02d}"]
            require(receipt['category']=='protocol_timing_error' and receipt['reward']==0
                    and receipt['source_sha256']==sha256(data.encode()).hexdigest(),'Wrong tested version')
            return data.encode()
    raise ValueError('No public test')


def sources(home):
    entry, = [r for r in read(home/'pool.json')['tasks'] if r['task_id']==TASK]
    require(entry['runner']==COMPOSED,'Wrong backend')
    folder=package(entry)/'fixtures/task003'
    items={name:(folder/(name+'.sv')).read_bytes() for name in ('reference','reference_shift')}
    for provider in ('deepseek','qwen'):
        key=f'{provider}-{KEY}-01'
        items[provider]=initial_failure(read(home/'primary'/key/'projection.json'))
    return items


def generate(home,compiler,runtime):
    result={name:simulate(raw,compiler,runtime) for name,raw in sources(home).items()}
    return dict(schema='paired-premature-probe-v1',task=TASK,bench=sha256(BENCH.encode()).hexdigest(),
                analyzer=sha(__file__),cases=result,model_starts=0)


if __name__=='__main__':
    data=read(OUT)
    require(data['bench']==sha256(BENCH.encode()).hexdigest() and data['analyzer']==sha(__file__),'Changed probe')
    require(set(data['cases'])=={'reference','reference_shift','deepseek','qwen'}
            and data['task']==TASK and data['model_starts']==0, 'Missing control')
    for label,item in data['cases'].items():
        if label in ('deepseek','qwen'):
            src=initial_failure(read(ROOT/'training'/f'{label}-{KEY}-01.json'))
            require(summarize(src,item['lines'])==item,'Recorded output changed')
        else:
            require(len(item['lines'])==80 and len(item['source'])==64 and
                    all(classify(item['lines'][n*10:n*10+10],n//2,n%2)==(None,'pass') for n in range(8))
                    and item['results']=={f'{i}:{op}':dict(cycle=None,reason='pass')
                                          for i in range(4) for op in ('R','W')}, 'Legal output rejected')
        print(label,Counter(e['reason'] for e in item['results'].values()))

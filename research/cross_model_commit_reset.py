"""Observe same-edge vs delayed retirement on the interrupted bridge. No rescoring."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_checkpoint import HOME, read, sha, require
from task_families.ahb_to_apb_v1 import generate

ROOT=HOME/'paired-study'
KEY='qwen-9df66e379eab748f348b-01'
TASK='a2p_r2_short_top_word_v1'
C=dict(task_id=TASK,base=0xffffffd0,size=48,transfer_bytes=[4],delivery='rtl_implementation')
TB="""
module tb;
logic clk=0,rst_n=0,hsel=1,hwrite=1,pready=0,pslverr=0;
logic [31:0] haddr=32'hffffffd0, hwdata=0, prdata=0;
logic [1:0] htrans=0;
logic [2:0] hsize=2;
wire hreadyout,hresp,psel,penable,pwrite;
wire [31:0] hrdata,paddr,pwdata;
wire [3:0] pstrb;
wire [2:0] pprot;
bridge dut(.*);
always #5 clk=~clk;
integer waits,remaining,committed=0,retired=0,early=0,reissued=0,reads=0;
integer pending=0,after_reset=0;
initial begin
 if(!$value$plusargs("waits=%d",waits)) $fatal;
 remaining=waits;
 repeat(3) @(negedge clk);
 rst_n=1;htrans=2;
 @(posedge clk); if(hreadyout!==1)$fatal;
 @(negedge clk);htrans=0;hwdata=32'hac743a1f;pending=1;
 repeat(20)begin
   @(negedge clk);
   if(early || committed)break;
   if(psel && penable && remaining==0)pready=1;
 end
 if(early)begin $display("OBS early");$finish;end
 if(committed!=1 || remaining!=0)$fatal;
 // Reset on the next edge irrespective of whether a response is still pending.
 rst_n=0; pready=0;pending=0;
 repeat(3)begin @(posedge clk); #1;if(psel && pwrite)reissued=1;end
 @(negedge clk);
 rst_n=1;after_reset=1;
 repeat(3)@(negedge clk);
 if(reissued)begin $display("OBS unexpected_setup");$finish;end
 hwrite=0;htrans=2;pready=1;
 @(posedge clk);if(hreadyout!==1)$fatal;
 @(negedge clk);htrans=0;
 repeat(20)begin
   @(posedge clk);
   if(hreadyout===1)begin
     if(hresp!==0 || hrdata!==32'hac743a1f)$fatal;
     #1;if(reads!=1 || reissued)$fatal;
     $display("OBS commit=%0d retired=%0d reads=%0d",committed,retired,reads);$finish;
   end
 end
 $fatal;
end
always @(posedge clk)begin
 if(rst_n && after_reset && psel && pwrite)reissued=1;
 if(rst_n && psel && penable)begin
   if(paddr!==0 || pprot!==0)$fatal;
   if(!pready)remaining=remaining-1;
   else if(pwrite)begin
     if(pwdata!==32'hac743a1f || pstrb!==15)$fatal;
     committed=committed+1;prdata<=pwdata;
   end else if(!after_reset || pstrb!==0)$fatal;
   else reads=reads+1;
 end
 if(pending && hreadyout)begin
   if(hresp!==0)$fatal;
   if(committed==0)early=1;
   retired=1;
 end
end
initial #2000 $fatal;
endmodule
"""


def source(root):
    r=read(root/'interruptions'/(KEY+'.json'))
    edits=[e['action']['content'] for e in r['trace'] if e['executed'] and e['action']['tool']=='edit']
    text=edits[-1]
    require(r['task']['task_id']==TASK and r['trial']==KEY and not r['submitted']
            and r['reward'] is None and r['category']=='test_timeout'
            and sha256(text.encode()).hexdigest()==r['candidate']
            and r['trace'][-1]['observation']['source_sha256']==r['candidate']
            and '[0xffffffd0, 0x100000000)' in r['initial']['spec.md'],'Wrong interrupted proposal')
    return text


def simulate(root,compiler,runtime):
    designs={'observed':source(root),'delayed':generate.reference(C),
             'registered':generate.reference(C,True),'premature':generate.reference(C,fault=3),
             'replayed_write':generate.reference(C,fault=11)}
    outcomes={}
    for name,text in designs.items():
        with TemporaryDirectory() as temp:
            path=Path(temp)/'source.sv'
            path.write_text(text+TB)
            subprocess.run([*compiler,'-g2012','-s','tb','-o','sim',path.name],cwd=temp,
                           check=True,capture_output=True,timeout=15)
            runs={}
            for waits in (1,4,7):
                log=subprocess.check_output([*runtime,'sim',f'+waits={waits}'],cwd=temp,text=True,timeout=10)
                result,=[line[4:] for line in log.splitlines() if line.startswith('OBS ')]
                want={'observed':'commit=1 retired=1 reads=1','replayed_write':'unexpected_setup',
                      'premature':'early'}.get(name,'commit=1 retired=0 reads=1')
                require(result==want,f'Unexpected retirement {name} wait={waits} {result}')
                runs[str(waits)]=result
            outcomes[name]=dict(source=sha256(text.encode()).hexdigest(),waits=runs)
    return dict(interruption=sha(root/'interruptions'/(KEY+'.json')),observations=outcomes,
                witness=sha256(TB.encode()).hexdigest(),model_starts=0,reward=None)


if __name__=='__main__':
    require(simulate(ROOT,['iverilog'],['vvp'])==read(ROOT/'commit-reset.json'),'Changed replay')
    print('Five designs, three wait lengths, no replacement verdict')

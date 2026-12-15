"""Trusted, finite pin drivers. No agent-supplied code or timing controls."""
from .objects import LEGAL, controls, rtl, substitute

COMMON = """`timescale 1ns/1ps
module tb;
logic clk=0, rst_n=0;
always #5 clk=!clk;
initial #20000 $fatal(1,"PB_ERROR timeout");
"""
APB = """
logic psel=0,penable=0,pwrite=0;
logic [31:0] addr,data;
logic [3:0] lanes;
wire [31:0] q[0:N-1];
wire [N-1:0] ready,err;
task automatic access_word(input int id,input bit wr,input int a,input int st,input int d);
  psel=1;penable=0;pwrite=wr;addr=a;lanes=wr?st:0;data=wr?d:0;
  @(posedge clk); if(ready !== '0) $fatal(1,"PB_ERROR setup");
  @(negedge clk);penable=1;
  repeat(WAITS) begin
    @(posedge clk);if(ready !== '0) $fatal(1,"PB_ERROR early");
    @(negedge clk);
  end
  @(posedge clk);
  if(ready !== '1 || err !== '0) $fatal(1,"PB_ERROR access");
  if(!wr) for(integer i=0;i<N;i++) $display("PB_OBS %0d %0d %08x",id,i,q[i]);
  @(negedge clk);psel=0;penable=0;
endtask
"""
FIFO = """
logic push=0,pop=0;
logic [7:0] in_id,out_id;
wire [N-1:0] err;
task automatic tick(input int id,input int op,input int a,input int b);
  rst_n=op!=4;push=op[0];pop=op[1];in_id=a;out_id=b;
  @(posedge clk);@(negedge clk);
  for(integer i=0;i<N;i++) $display("PB_OBS %0d %0d %08x",id,i,{31'b0,err[i]});
endtask
"""
AHB = """
logic [1:0] trans=0;
logic [31:0] addr=0;
logic [2:0] size=0;
wire [N-1:0] sel,en,wr,ready,resp;
wire [31:0] local_word[0:N-1],data[0:N-1],rdata[0:N-1];
wire [3:0] lanes[0:N-1];
wire [2:0] prot[0:N-1];
task automatic transfer(input int id,input int a,input int sz);
  logic [N-1:0] setup,done;
  logic [35:0] seen[0:N-1];
  setup=0;done=0;addr=a;size=sz;trans=2;
  @(posedge clk);
  if(ready !== '1 || resp !== '0 || sel !== '0) $fatal(1,"PB_ERROR accept");
  @(negedge clk);trans=0;
  // Allow the registered control its extra capture edge.
  repeat(5) begin
    @(posedge clk);
    for(integer i=0;i<N;i++) begin
      if(resp[i] !== 0 || (ready[i] !== done[i])) $fatal(1,"PB_ERROR completion");
      if(sel[i]===1) begin
        if(done[i] || en[i]!==setup[i] || wr[i]!==1 || prot[i]!==0)
          $fatal(1,"PB_ERROR phase");
        if(!setup[i]) begin
          setup[i]=1;seen[i]={local_word[i],lanes[i]};
        end else begin
          if(seen[i]!=={local_word[i],lanes[i]}) $fatal(1,"PB_ERROR stability");
          done[i]=1;
        end
      end else if(sel[i]!==0 || en[i]!==0 || (setup[i]&&!done[i]))
        $fatal(1,"PB_ERROR missing phase");
    end
    @(negedge clk);
  end
  if(done !== '1 || ready !== '1) $fatal(1,"PB_ERROR incomplete");
  for(integer i=0;i<N;i++) $display("PB_OBS %0d %0d %09x",id,i,seen[i]);
endtask
"""


def render(c,rows,role,extra=None):
    if role not in ('public','terminal','heldout') or (role=='heldout')!=(extra is not None):
        raise ValueError('Separate reserved control required')
    devices=[rtl(c,k) for k in LEGAL+controls(c)]
    if extra is not None:
        devices.append(extra)
    calls=[]
    if 'registers' in c:
        body=APB.replace('WAITS',str(c['wait_cycles']))
        ports='clk,rst_n,psel,penable,pwrite,addr,data,lanes,q[@],ready[@],err[@]'
        for i,(a,s,d) in enumerate(rows):
            calls.append("access_word(%d,1,32'h%08x,%d,32'h%08x); access_word(%d,0,32'h%08x,0,0);"%(i,a,s,d,i,a))
    elif 'base' in c:
        body=AHB
        ports=("clk,rst_n,1'b1,trans,addr,32'h12345678,1'b1,size,ready[@],resp[@],rdata[@],"
               "sel[@],en[@],wr[@],local_word[@],data[@],lanes[@],prot[@],1'b1,1'b0,32'b0")
        for i,(a,n) in enumerate(rows):
            calls.append("transfer(%d,32'h%08x,%d);"%(i,a,n.bit_length()-1))
    else:
        body=FIFO
        ports='clk,rst_n,push,pop,in_id,out_id,err[@]'
        calls=['tick(%d,%d,%d,%d);'%(i,*row) for i,row in enumerate(rows)]
    parts=[]
    top=[COMMON,'localparam integer N=%d;'%len(devices),body]
    module='fifo_checker' if 'depth' in c else 'bridge'
    for i,text in enumerate(devices):
        parts.append(substitute(text,'module '+module+'(', 'module dut%d('%i))
        top.append('dut%d u%d(%s);'%(i,i,ports.replace('@',str(i))))
    top.append('initial begin repeat(%d) @(negedge clk); rst_n=1;'%({'public':2,'terminal':3,'heldout':4}[role]))
    top.extend(calls)
    top.append('$display("PB_DONE %d %d");$finish;end endmodule'%(len(rows),len(devices)))
    return ('\n'.join(parts+top)+'\n').encode()

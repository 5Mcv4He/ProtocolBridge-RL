`timescale 1ns/1ps
module monitor;
logic clk=0,rst_n,s_awvalid,s_wvalid,s_arvalid,s_bready,s_rready;
logic [31:0] s_awaddr,s_wdata,s_araddr;
logic [3:0] s_wstrb;
logic [2:0] pready,pslverr;
logic [95:0] prdata;
wire s_awready,s_wready,s_arready,s_bvalid,s_rvalid,penable,pwrite;
wire [31:0] s_rdata,paddr,pwdata;
wire [1:0] s_bresp,s_rresp;
wire [3:0] pstrb;
wire [2:0] pprot,psel;
bridge dut(.*);
localparam integer N=TRANSFERS;
reg [71:0] vec[0:N-1];
integer i,t,j,phase,delay_left,held,request;
reg aw,w,ar,wr;
reg [31:0] addr,offset,datum,read_value;
reg [2:0] lane;
reg err;
reg [3:0] be;
reg [1:0] response;
task mismatch(input string key,input [31:0] want,input [31:0] got);
 begin $display("DIFF %0d %s %h %h",i,key,want,got);$finish;end
endtask
initial begin
 $readmemh("input.mem",vec);
 rst_n=0;s_bready=0;s_rready=0;s_awvalid=0;s_wvalid=0;s_arvalid=0;
 pready=0;pslverr=0;prdata=0;s_awaddr=0;s_araddr=0;s_wdata=0;s_wstrb=0;
 repeat(3) begin #4;clk=1;#4;clk=0;end
 rst_n=1;
 for(i=0;i<N;i=i+1) begin
  {addr,offset,lane,wr,be}=vec[i];
  err=i%3==1;
  response=lane==0 ? 3 : (err ? 2 : 0);
  datum=32'h8123ab55 ^ (i*113);
  read_value=32'h345678ba ^ i;
  aw=0;w=0;ar=0;held=0;phase=0;delay_left=i%4;request=0;
  for(t=0;t<100 && phase!=4;t=t+1) begin
   s_awvalid=wr && !aw && (i%3!=1 || t>=5);
   s_wvalid=wr && !w && (i%3!=2 || t>=4);
   s_arvalid=!wr && !ar;
   s_awaddr=s_awvalid ? addr : ~addr;
   s_araddr=s_arvalid ? addr : ~addr;
   s_wdata=s_wvalid ? datum : ~datum;
   s_wstrb=s_wvalid ? be : ~be;
   s_bready=held>=4;s_rready=held>=4;
   pready=(phase==2 && delay_left==0) ? lane : ~lane;
   pslverr=err ? lane : ~lane;
   prdata={3{~read_value}};
   for(j=0;j<3;j=j+1) if(lane[j]) prdata[32*j+:32]=read_value;
   #4;
   if(phase<3 && (s_bvalid!==0 || s_rvalid!==0))
    mismatch("early",0,{s_bvalid,s_rvalid});
   if(phase==2 || (phase==1 && psel!==0)) begin
    if(psel!==lane) mismatch("target",lane,psel);
    if(penable!==(phase==2)) mismatch("enable",phase==2,penable);
    if(paddr!==offset) mismatch("offset",offset,paddr);
    if(pwrite!==wr) mismatch("direction",wr,pwrite);
    if(pprot!==0) mismatch("prot",0,pprot);
    if(pstrb!==(wr ? be : 4'b0)) mismatch("lanes",wr ? be : 4'b0,pstrb);
    if(wr && pwdata!==datum) mismatch("payload",datum,pwdata);
    if(phase==1) phase=2;
    else if(delay_left==0) phase=3;
    else delay_left=delay_left-1;
   end else begin
    if({psel,penable}!==0) mismatch("unowned",0,{psel,penable});
    if(phase==3) begin
     if((wr?s_rvalid:s_bvalid)!==0) mismatch("owner",0,wr?s_rvalid:s_bvalid);
     if((wr?s_bvalid:s_rvalid)===1) begin
      if((wr?s_bresp:s_rresp)!==response) mismatch("response",response,wr?s_bresp:s_rresp);
      if(!wr && s_rdata!==(lane==0 ? 32'b0 : read_value))
       mismatch("read",lane==0 ? 32'b0 : read_value,s_rdata);
      if(held==4) phase=4;
      held=held+1;
     end else if(held>0) mismatch("lost",1,wr?s_bvalid:s_rvalid);
    end
   end
   if(s_awvalid && s_awready) aw=1;
   if(s_wvalid && s_wready) w=1;
   if(s_arvalid && s_arready) ar=1;
   if(phase==0 && ((aw&&w)||ar)) phase=lane==0 ? 3 : 1;
   clk=1;#4;clk=0;
  end
  if(phase!=4) mismatch("progress",4,phase);
 end
 #4;
 if({psel,penable,s_bvalid,s_rvalid}!==0) mismatch("ghost",0,{psel,penable,s_bvalid,s_rvalid});
 $display("COMPLETE %0d",N);$finish;
end
endmodule

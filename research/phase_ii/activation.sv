// Single complete transaction per vector. Change payload after acceptance;
// a late mux of a live pin must not appear to be a buffered request.
logic rst_n=0,s_awvalid,s_wvalid,s_arvalid,s_bready,s_rready,pready,pslverr;
logic [31:0] s_awaddr,s_wdata,s_araddr,prdata;
logic [3:0] s_wstrb;
wire s_awready,s_wready,s_arready,s_bvalid,s_rvalid,psel,penable,pwrite;
wire [31:0] s_rdata,paddr,pwdata;
wire [1:0] s_bresp,s_rresp;
wire [3:0] pstrb;
wire [2:0] pprot;
bridge dut(.*);
logic wr,err;
logic [31:0] addr,data,sample;
logic [3:0] strb;
logic [4:0] ad,wd,waits,stall;
integer cycle,blocked;
bit aw,w,ar,setup_seen,completed,retire;
task step;
begin : txn
  {wr,addr,data,strb,ad,wd,waits,stall,err}=vectors[i];
  sample=32'h3910ba35 ^ addr ^ i;
  if(i==0) begin
    repeat(3) begin #4; clk=1; #6; clk=0; end
    rst_n=1;
  end
  aw=0; w=0; ar=0; setup_seen=0; completed=0; retire=0; blocked=0;
  for(cycle=0;cycle<130;cycle=cycle+1) begin
    s_awvalid=wr && !aw && cycle>=ad;
    s_wvalid=wr && !w && cycle>=wd;
    s_arvalid=!wr && !ar;
    s_awaddr=aw ? ~addr : addr;
    s_araddr=ar ? ~addr : addr;
    s_wdata=w ? ~data : data;
    s_wstrb=w ? ~strb : strb;
    s_bready=blocked>stall; s_rready=blocked>stall;
    pready=setup_seen && !completed && !waits;
    pslverr=pready && err; prdata=pready ? sample : ~sample;
    #4;
    if(completed) begin
      if({psel,penable}!==0) begin $display("DIFF %0d duplicate 0 %b",i,{psel,penable}); $finish; end
      if({s_bvalid,s_rvalid}!==0 || blocked>0) begin
        if({s_bvalid,s_rvalid}!=={wr,!wr}) begin $display("DIFF %0d valid %b %b",i,{wr,!wr},{s_bvalid,s_rvalid}); $finish; end
        if((wr?s_bresp:s_rresp)!=={err,1'b0}) begin $display("DIFF %0d error %b %b",i,{err,1'b0},wr?s_bresp:s_rresp); $finish; end
        if(!wr && s_rdata!==sample) begin $display("DIFF %0d data %h %h",i,sample,s_rdata); $finish; end
        retire=blocked>stall; blocked=blocked+1;
      end
    end else begin
      if({s_bvalid,s_rvalid}!==0) begin $display("DIFF %0d early 0 %b",i,{s_bvalid,s_rvalid}); $finish; end
      if(setup_seen || {psel,penable}!==0) begin
        if(!(wr ? aw && w : ar)) begin $display("DIFF %0d unaccepted 1 0",i); $finish; end
        if({psel,penable}!=={1'b1,setup_seen}) begin $display("DIFF %0d phase %b %b",i,{1'b1,setup_seen},{psel,penable}); $finish; end
        if(paddr!==addr) begin $display("DIFF %0d address %h %h",i,addr,paddr); $finish; end
        if({pwrite,pstrb,pprot}!=={wr,strb,3'b0}) begin $display("DIFF %0d control %h %h",i,{wr,strb,3'b0},{pwrite,pstrb,pprot}); $finish; end
        if(wr && pwdata!==data) begin $display("DIFF %0d write %h %h",i,data,pwdata); $finish; end
        if(!setup_seen) setup_seen=1;
        else if(pready) completed=1;
        else waits=waits-1;
      end
    end
    if(s_awvalid && s_awready) aw=1;
    if(s_wvalid && s_wready) w=1;
    if(s_arvalid && s_arready) ar=1;
    clk=1; #6; clk=0;
    if(retire) disable txn;
  end
  $display("DIFF %0d deadline 1 0",i); $finish;
end
endtask

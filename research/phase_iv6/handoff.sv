// A full-word write then a full-word read. The second address either
// waits at the input until completion or is presented after an idle cycle.
logic rst_n,hsel,hwrite,pready,pslverr;
logic [1:0] htrans;
logic [2:0] hsize;
logic [31:0] haddr,hwdata,prdata,base,last_offset;
wire hreadyout,hresp,psel,penable,pwrite;
wire [31:0] hrdata,paddr,pwdata;
wire [3:0] pstrb;
wire [2:0] pprot;
integer access_count,cycle,phase;
logic overlap,cancel,stall;
logic [31:0] sampled;
bridge dut(.*);

task tick;
  begin #5;clk=1;#5;clk=0;end
endtask

task reject(input string cause);
  begin $display("DIFF %0d %s 1 0",i,cause);$finish;end
endtask

task address(input logic wr);
  begin
    hsel=1;htrans=2;hsize=2;hwrite=wr;
    haddr=wr ? base : base+last_offset;
    hwdata=32'h55aadc12;
    #1;
    if(hreadyout!==1 || hresp!==0 || {psel,penable}!==0)reject("idle");
    tick;
  end
endtask

task response(input logic wr);
  begin : waiting
    // No new transfer is accepted on a stalled edge.
    htrans=(wr && overlap) ? 2 : 0;
    hwrite=!wr;haddr=wr ? base+last_offset : base;
    hwdata=wr ? 32'ha5532ced : 32'h28ca0100;
    phase=0;access_count=0;
    for(cycle=1;cycle<=32;cycle=cycle+1)begin
      pready=phase==1 && (!stall || access_count==7);
      prdata=pready ? 32'h79a315b2 : 32'hc0ffee01;
      #2;
      if(phase==0)begin
        if(penable!==0)reject("early_enable");
        if(psel===1)begin phase=1; sampled=pwdata; end
        else if(psel!==0)reject("select_unknown");
      end else if(phase==1)begin
        if({psel,penable}!==3)reject("lost_access");
        if(pwdata!==sampled)reject("unstable_data");
        if(pready)phase=2;
        access_count=access_count+1;
      end else if({psel,penable}!==0)reject("duplicate");
      if(psel)begin
        if(paddr!==(wr ? 0 : last_offset))reject("address");
        if(pwrite!==wr)reject("direction");
        if(pstrb!==(wr ? 15 : 0) || pprot!==0)reject("attribute");
        if(wr && pwdata!==hwdata)reject("write_data");
      end
      if(hresp!==0)reject("unexpected_error");
      if(hreadyout===1)begin
        if(phase!=2)reject(wr ? "early_write" : "early_read");
        if(!wr && hrdata!==32'h79a315b2)reject("read_data");
        tick;
        disable waiting;
      end else if(hreadyout!==0)reject("unknown_ready");
      tick;
      if(wr && cancel && access_count==1)begin
        // Abort while in Access wait. Sample the synchronous reset once.
        rst_n=0;tick;rst_n=1;#1;
        if({psel,penable,hreadyout}!==3'b001)reject("cancellation");
        disable waiting;
      end
    end
    reject(wr ? "write_timeout" : "read_timeout");
  end
endtask

task step;
  begin
    {base,last_offset,stall,overlap,cancel}=vectors[i];
    rst_n=0;hsel=1;hwrite=0;htrans=0;hsize=2;haddr=0;
    hwdata=0;pready=0;pslverr=0;prdata=0;
    repeat(2)tick;
    rst_n=1;
    address(1);
    response(1);
    if(!overlap)address(0);
    response(0);
    pready=0;#1;
    if(psel!==0 || penable!==0)reject("extra_access");
  end
endtask

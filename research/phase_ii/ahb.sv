// Each vector drives one transfer. A follow-up read retains the prior write.
// Advance the target only after observing an actual Setup and each Access.
logic rst_n,hsel,hwrite,pready,pslverr,wr,inject,flip,follow,poison;
logic [1:0] htrans;
logic [2:0] hsize;
logic [31:0] haddr,hwdata,prdata,local_addr,payload,mask,prior_data;
logic [3:0] lanes;
logic [3:0] delay_edges;
wire hreadyout,hresp,psel,penable,pwrite;
wire [31:0] hrdata,paddr,pwdata;
wire [3:0] pstrb;
wire [2:0] pprot;
integer phase,j;
bridge dut(.*);
task step;
begin : transfer
  hsel=1; htrans=0; pready=0; pslverr=0; prdata=0;
  {haddr,hsize,wr,local_addr,lanes,payload,delay_edges,inject,flip,follow,poison}=vectors[i];
  hwrite=wr; hwdata=~payload;
  mask={{8{lanes[3]}},{8{lanes[2]}},{8{lanes[1]}},{8{lanes[0]}}};
  if(!follow) begin
    rst_n=0;
    repeat(2) begin #5; clk=1; #5; clk=0; end
  end
  if({psel,penable,hreadyout}!==3'b001) begin $display("DIFF %0d reset 1 0",i); $finish; end
  rst_n=1; htrans=2;
  #5;
  if(hreadyout!==1) begin $display("DIFF %0d accept 1 %b",i,hreadyout); $finish; end
  clk=1; #5; clk=0;
  // IDLE has no new address request. Direction, size and address are no longer
  // those of the accepted transfer. Write data belongs to this data phase.
  htrans=0; haddr=~haddr; hwrite=wr^flip; hsize=(hsize==2)?0:2;
  hwdata=payload; phase=0;
  if(poison && wr) begin
    for(integer lane=0;lane<4;lane=lane+1)
      if(!lanes[lane]) hwdata[8*lane+:8]='x;
  end
  for(j=1;j<=32;j=j+1) begin
    pready=(phase==1 && delay_edges==0); pslverr=pready && inject;
    prdata=pready?payload:~payload;
    #5;
    if (phase==0) begin
      if ({psel,penable}===2'b10) begin phase=1; prior_data=pwdata; end
      else if ({psel,penable}!==0) begin $display("DIFF %0d setup 0 %b",i,{psel,penable}); $finish; end
    end else if(phase==1) begin
      if ({psel,penable}!==2'b11) begin $display("DIFF %0d access 11 %b",i,{psel,penable}); $finish; end
      if ((wr || follow) && pwdata!==prior_data) begin $display("DIFF %0d unstable %h %h",i,prior_data,pwdata); $finish; end
      if (pready) phase=2;
      else delay_edges=delay_edges-1;
    end else if ({psel,penable}!==0) begin $display("DIFF %0d duplicate 0 %b",i,{psel,penable}); $finish; end
    if (psel) begin
      if(paddr!==local_addr) begin $display("DIFF %0d mapping %h %h",i,local_addr,paddr); $finish; end
      if(pwrite!==wr) begin $display("DIFF %0d direction %b %b",i,wr,pwrite); $finish; end
      if(pprot!==0) begin $display("DIFF %0d protection 0 %h",i,pprot); $finish; end
      if(pstrb!==(wr?lanes:4'b0)) begin $display("DIFF %0d strobe %h %h",i,(wr?lanes:4'b0),pstrb); $finish; end
      if(wr && ((^pwdata===1'bx) || (pwdata&mask)!==(payload&mask))) begin
        $display("DIFF %0d write %h %h",i,payload,pwdata); $finish;
      end
    end
    if(phase<2) begin
      if({hreadyout,hresp}!==0) begin $display("DIFF %0d early 0 %b",i,{hreadyout,hresp}); $finish; end
    end else if(phase==3) begin
      if({hreadyout,hresp}!==2'b11) begin $display("DIFF %0d error_end 11 %b",i,{hreadyout,hresp}); $finish; end
      phase=4;
    end else if(inject) begin
      if({hreadyout,hresp}===2'b01) phase=3;
      else if({hreadyout,hresp}!==0) begin $display("DIFF %0d error_start 01 %b",i,{hreadyout,hresp}); $finish; end
    end else begin
      if(hresp!==0) begin $display("DIFF %0d response 0 %b",i,hresp); $finish; end
      if(hreadyout===1) begin
        if(!wr && (hrdata&mask)!==(payload&mask)) begin
          $display("DIFF %0d readback %h %h",i,payload,hrdata); $finish;
        end
        phase=4;
      end
    end
    clk=1; #5; clk=0;
    if(phase==4) disable transfer;
  end
  $display("DIFF %0d deadline 1 0",i); $finish;
end
endtask

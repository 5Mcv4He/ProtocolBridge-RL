localparam N=TARGET_COUNT;
logic rst_n,hsel,hwrite,wr,err;
logic [1:0] htrans;
logic [2:0] hsize,remaining;
logic [31:0] haddr,hwdata,payload,local_addr,mask,setup_data;
logic [3:0] lanes;
logic [N-1:0] sel,pready,pslverr;
logic [N-1:0][31:0] prdata;
wire [N-1:0] psel;
wire hreadyout,hresp,pwrite,penable;
wire [31:0] hrdata,paddr,pwdata;
wire [3:0] pstrb;
wire [2:0] pprot;
integer j,k;
bit setup_seen,completed,second,retire;
bridge dut(.*);
task step;
begin : request
  {haddr,hsize,wr,sel,local_addr,lanes,payload,remaining,err}=vectors[i];
  mask={{8{lanes[3]}},{8{lanes[2]}},{8{lanes[1]}},{8{lanes[0]}}};
  rst_n=0; hsel=1; hwrite=wr; htrans=0; hwdata=~payload;
  pready=0; pslverr=0; prdata=0;
  repeat(2) begin #5; clk=1; #5; clk=0; end
  rst_n=1; htrans=2; #5;
  if(hreadyout!==1) begin $display("DIFF %0d accept 1 %b",i,hreadyout); $finish; end
  clk=1; #5; clk=0;
  htrans=0; haddr=0; hsize=2; hwrite=!wr; hwdata=payload;
  setup_seen=0; completed=0; second=0; retire=0;
  for(j=1;j<=32;j=j+1) begin
    // Invert each unselected response. Vary selected data outside completion.
    for(k=0;k<N;k=k+1) begin
      pready[k]=(setup_seen && !completed && !remaining)==sel[k];
      pslverr[k]=(sel[k]==err);
      prdata[k]=(sel[k] && pready[k]) ? payload : ~payload;
    end
    #5;
    if(completed || !sel) begin
      if({psel,penable}!==0) begin $display("DIFF %0d extra 0 %h",i,{psel,penable}); $finish; end
      if(second) begin
        if({hresp,hreadyout}!==2'b11) begin $display("DIFF %0d tail 11 %b",i,{hresp,hreadyout}); $finish; end
        retire=1;
      end else if({hresp,hreadyout}!==0) begin
        if({hresp,hreadyout}!=={err,!err}) begin $display("DIFF %0d response %b %b",i,{err,!err},{hresp,hreadyout}); $finish; end
        if(!err && !wr && (hrdata&mask)!==(payload&mask)) begin
          $display("DIFF %0d read %h %h",i,payload&mask,hrdata&mask); $finish;
        end
        second=err; retire=!err;
      end
    end else begin
      if({hresp,hreadyout}!==0) begin $display("DIFF %0d early 0 %b",i,{hresp,hreadyout}); $finish; end
      if(setup_seen || {psel,penable}!==0) begin
        if({psel,penable}!=={sel,setup_seen}) begin $display("DIFF %0d target %b %b",i,{sel,setup_seen},{psel,penable}); $finish; end
        if(paddr!==local_addr) begin $display("DIFF %0d address %h %h",i,local_addr,paddr); $finish; end
        if({pwrite,pprot,pstrb}!=={wr,3'b0,wr?lanes:4'b0}) begin
          $display("DIFF %0d control %h %h",i,{wr,3'b0,wr?lanes:4'b0},{pwrite,pprot,pstrb}); $finish;
        end
        if(wr && ((^pwdata===1'bx) || (pwdata&mask)!==(payload&mask))) begin
          $display("DIFF %0d write %h %h",i,payload,pwdata); $finish;
        end
        if(!setup_seen) begin setup_seen=1; setup_data=pwdata; end
        else begin
          if(pwdata!==setup_data) begin $display("DIFF %0d stable %h %h",i,setup_data,pwdata); $finish; end
          if(!remaining) completed=1;
          else remaining=remaining-1;
        end
      end
    end
    clk=1; #5; clk=0;
    if(retire) disable request;
  end
  $display("DIFF %0d deadline 1 0",i); $finish;
end
endtask

// Three address acceptance points on one finite bridge. Internal signals are
// forced only in the fixed-point probe. A separate invocation checks real pins.
module ready_sites;
  reg clk=0, rst_n=0, hsel=1, hwrite=0, pready=0, pslverr=0;
  reg [1:0] htrans=0;
  reg [2:0] hsize=2;
  reg [31:0] haddr=0, hwdata=0, prdata=0;
  wire hreadyout,hresp,psel,penable,pwrite;
  wire [31:0] hrdata,paddr,pwdata;
  wire [3:0] pstrb;
  wire [2:0] pprot;
  bridge u(.*);
  integer site, phase, waits;
  reg [31:0] first, successor;
  task tick;
    begin #2 clk=1; #2 clk=0; #2; end
  endtask
  task access(input [31:0] local_addr, input integer delay_cycles);
    integer i;
    begin
      if ({psel,penable,pwrite,paddr,pstrb,pprot,hreadyout,hresp}
            !== {3'b100,local_addr,9'd0}) $fatal(1,"setup");
      tick;
      for(i=0;i<delay_cycles;i=i+1) begin
        if ({psel,penable,pwrite,paddr,pstrb,pprot,hreadyout,hresp}
              !== {3'b110,local_addr,9'd0}) $fatal(1,"wait");
        tick;
      end
      pready=1; #2;
      if ({psel,penable,pwrite,paddr,pstrb,pprot}
            !== {3'b110,local_addr,7'd0}) $fatal(1,"access");
    end
  endtask
  initial begin
    tick;
    if ({hreadyout,psel,penable} !== 3'b100) $fatal(1,"reset");
    rst_n=1;
    if ($value$plusargs("probe=%d",site)) begin
      if (!$value$plusargs("addr=%h",haddr)) $fatal;
      // Break the feedback loop and read READY for both possible accept values.
      force u.ap_req=0;
      case (site)
        0: force u.st=u.S_IDLE;
        1: force u.st=u.S_ACCESS;
        2: force u.st=u.S_ERR2;
        default: $fatal;
      endcase
      pready=1; htrans=2; #2;
      if (u.ap_req!==0 || hreadyout!==1) $fatal;
      force u.ap_req=1; #2;
      if (u.ap_req!==1 || (^hreadyout)===1'bx) $fatal;
      $display("PROBE %d 1 %b",site,hreadyout);
    end else begin
      // From here on the two transfers are driven exclusively through pins.
      if (!$value$plusargs("phase=%d",phase) || !$value$plusargs("waits=%d",waits)
          || !$value$plusargs("next=%h",successor)) $fatal;
      first=(phase==2)?32'h80000000:32'h80000008;
      haddr=first; htrans=2; #2;
      if ({hreadyout,hresp,psel}!==3'b100) $fatal(1,"initial acceptance");
      tick;
      haddr=successor; prdata=32'habc12345;
      if (phase==2) begin
        #2;
        if ({psel,penable,hreadyout,hresp}!==4'b0001) $fatal(1,"error first");
        tick;
        if ({psel,penable,hreadyout,hresp}!==4'b0011) $fatal(1,"error second");
      end else begin
        pslverr=(phase==1);
        access(4,waits);
        if (phase==1) begin
          if (hreadyout!==0) $fatal(1,"premature response");
          tick;
          pready=0; pslverr=0; #2;
          if ({psel,penable,hreadyout,hresp}!==4'b0001) $fatal(1,"slave error first");
          tick;
          if ({psel,penable,hreadyout,hresp}!==4'b0011) $fatal(1,"slave error second");
        end else if ({hreadyout,hresp,hrdata}!=={2'b10,prdata}) $fatal(1,"read response");
      end
      tick;
      htrans=0; haddr=0; pready=0; prdata=32'h2dcab965; #2;
      access(successor-32'h80000004,1);
      if ({hreadyout,hresp,hrdata}!=={2'b10,prdata}) $fatal(1,"successor");
      tick;
      if ({hreadyout,hresp,psel,penable}!==4'b1000) $fatal(1,"idle");
      $display("PIN_OK");
    end
    $finish;
  end
endmodule

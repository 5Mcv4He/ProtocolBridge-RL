// A single address phase. End before issuing a second request.
module ready_probe;
  reg clk=0, rst_n=0, hsel=1, hwrite=0, pready=1, pslverr=0;
  reg [1:0] htrans=0;
  reg [2:0] hsize=2;
  reg [31:0] haddr, hwdata=0, prdata=0;
  wire hreadyout,hresp,psel,penable,pwrite;
  wire [31:0] hrdata,paddr,pwdata;
  wire [3:0] pstrb;
  wire [2:0] pprot;
  integer mode,changes=0;
  bridge u(.*);
  always #5 clk=~clk;
  always @(hreadyout) begin
    if ($time==20 && mode==2) begin
      changes=changes+1;
      if (changes==64) begin
        $display("LOOP %d %d", $time,changes);
        $finish;
      end
    end
  end
  initial begin
    if (!$value$plusargs("addr=%h",haddr) || !$value$plusargs("mode=%d",mode)) $fatal;
    #19;
    if (hreadyout!==1 || u.accept!==0 || u.state!==0) $fatal;
    if (mode==0) force u.accept=0;
    if (mode==1) force u.accept=1;
    #1 rst_n=1;
    if (mode!=3) htrans=2;
    #4;
    $display("SETTLED %d %b %b",$time,u.accept,hreadyout);
    $finish;
  end
endmodule

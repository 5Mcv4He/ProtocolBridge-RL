module word_probe;
  reg clk=0,rst_n=0,hsel=1,hwrite=1,pready=0,pslverr=0;
  reg [1:0] htrans=0;
  reg [2:0] hsize=2;
  reg [31:0] haddr, hwdata=0,prdata=0, value;
  integer stalls;
  wire hreadyout,hresp,psel,penable,pwrite;
  wire [31:0] hrdata,paddr,pwdata;
  wire [3:0] pstrb;
  wire [2:0] pprot;
  bridge u(.*);
  always #5 clk=~clk;
  always @(posedge clk) if (rst_n) begin
    $display("WORD %b %b %b %b %b %b %b %h %h %h",htrans[1],hreadyout,hresp,
             psel,penable,pready,pwrite,paddr,pstrb,pwdata);
  end
  initial begin
    if (!$value$plusargs("addr=%h",haddr)) $fatal;
    if (!$value$plusargs("data=%h",value)) $fatal;
    if (!$value$plusargs("waits=%d",stalls)) $fatal;
    #20 rst_n=1; htrans=2;
    #10 htrans=0; hwdata=value;
    wait(psel===1 && penable===1);
    repeat(stalls) @(posedge clk);
    @(negedge clk) pready=1;
    repeat(4) @(posedge clk);
    @(negedge clk) $finish;
  end
  initial #200 $fatal;
endmodule

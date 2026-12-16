module boundary_probe;
  reg clk=0,rst_n=0,hsel=1,hwrite=1,pready=0,pslverr=0;
  reg [1:0] htrans=0;
  reg [2:0] hsize=2;
  reg [31:0] haddr,hwdata=0,prdata=0;
  wire hreadyout,hresp,psel,penable,pwrite;
  wire [31:0] hrdata,paddr,pwdata;
  wire [3:0] pstrb;
  wire [2:0] pprot;
  bridge u(.*);
  always #5 clk=~clk;
  always @(posedge clk) if (rst_n) begin
    $display("WINDOW %b %b %b %b %b %b %b %h %h %h",htrans[1],hreadyout,hresp,
             psel,penable,pready,pwrite,paddr,pstrb,pwdata);
  end
  initial begin
    if (!$value$plusargs("addr=%h",haddr)) $fatal;
    #20 rst_n=1; htrans=2;
    #10 htrans=0; hwdata=32'h12ab34cd;
    #40 pready=1;
    #60 $finish;
  end
endmodule

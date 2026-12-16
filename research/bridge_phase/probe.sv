module probe;
  reg clk=0,rst_n=0,hsel=1,hwrite=0,pready=0,pslverr=0;
  reg [1:0] htrans=0;
  reg [2:0] hsize=2;
  reg [31:0] haddr=32'hffff0004,hwdata=0,prdata=32'h12345678;
  wire hreadyout,hresp,psel,penable,pwrite;
  wire [31:0] hrdata,paddr,pwdata;
  wire [3:0] pstrb;
  wire [2:0] pprot;
  bridge u(.*);
  always #5 clk=~clk;
  always @(posedge clk) begin
    $display("EDGE %0d %b %b %b %b %b %b", $time,rst_n,htrans[1],hreadyout,psel,penable,pready);
    $fflush();
  end
  initial begin
    #10 rst_n=1;
    #10 htrans=2;
    #10 htrans=0;
    #20 pready=1;
    #20 $finish;
  end
endmodule

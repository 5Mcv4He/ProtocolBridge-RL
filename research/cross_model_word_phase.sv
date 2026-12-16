module word_phase;
  reg clk=0,rst_n=0,hsel=1,hwrite=1,pready=0,pslverr=0;
  reg [1:0] htrans=0;
  reg [2:0] hsize;
  reg [31:0] haddr,hwdata=32'h50aa0421,prdata=0;
  wire hreadyout,hresp,psel,penable,pwrite;
  wire [31:0] hrdata,paddr,pwdata;
  wire [3:0] pstrb;
  wire [2:0] pprot;
  integer ready_at,t;
  bridge u(.*);
  always #5 clk=~clk;
  initial begin
    if (!$value$plusargs("addr=%h",haddr) || !$value$plusargs("size=%d",hsize)
        || !$value$plusargs("ready=%d",ready_at)) $fatal;
    #20 rst_n=1; htrans=2;
    for(t=0;t<=34;t=t+1) begin
      pready=(t>=ready_at);
      @(posedge clk);
      $display("A %d %b %b %b %b %b %b %h %h %h %h",t,hreadyout,hresp,
               psel,penable,pready,pwrite,paddr,pstrb,pwdata,pprot);
      @(negedge clk);
      // IDLE address can change. Keep the requested data stable until completion.
      if(t==0) begin htrans=0; haddr=32'hc0ac002c; hwdata=32'h12ab34cd; end
    end
    $display("A_DONE");
    $finish;
  end
endmodule

// Fixed post-hoc test of archived, hash-bound bridge implementations.
// Public research stimulus. No UVM, model or privileged transaction inputs.
module tb;
  bit clk, rst_n, s_awvalid, s_wvalid, s_bready, s_arvalid, s_rready, pready, pslverr;
  bit [31:0] s_awaddr, s_wdata, s_araddr, prdata;
  bit [3:0] s_wstrb;
  wire s_awready, s_wready, s_bvalid, s_arready, s_rvalid, psel, penable, pwrite;
  wire [1:0] s_bresp, s_rresp;
  wire [31:0] s_rdata, paddr, pwdata;
  wire [2:0] pprot;
  wire [3:0] pstrb;
  bridge dut(.*);
  always #5 clk = !clk;
  int serial, ticks;
  always @(posedge clk) begin
    ticks++;
    $display("C %0d %0d %b %b%b %h %b%b %h %h %b%b %h %b%b%b%b %h %h %h %h %b %h %b%b %b %b%b %b %h",
      serial,ticks,rst_n,s_awvalid,s_awready,s_awaddr,s_wvalid,s_wready,s_wdata,s_wstrb,
      s_arvalid,s_arready,s_araddr,psel,penable,pready,pwrite,paddr,pwdata,pstrb,pprot,
      pslverr,prdata,s_bvalid,s_bready,s_bresp,s_rvalid,s_rready,s_rresp,s_rdata);
    if(ticks>=20000) begin $display("WATCHDOG"); $finish; end
  end
  task automatic reset_bus();
    rst_n=0;
    s_awvalid=0; s_wvalid=0; s_arvalid=0;
    pready=0; s_bready=0; s_rready=0;
    repeat(3) @(negedge clk);
    rst_n=1;
    repeat(2) @(negedge clk);
  endtask
  task automatic request(input integer n, input bit wr, input integer cut);
    int delay_count;
    bit [31:0] value;
    bit error;
    serial=n;
    s_awaddr=32'h81000000+n*4;
    s_wdata=32'h598afc30 ^ (n*32'h01010101);
    s_wstrb=n[3:0];
    s_araddr=32'h42000000+n*4;
    value=32'h89002100+n;
    error=n[0];
    if(wr) begin
      fork
        begin
          if(cut!=2) begin
            if(n%3==1) repeat(23) @(negedge clk);
            s_awvalid=1;
            do @(posedge clk); while(s_awready!==1'b1);
            @(negedge clk); s_awvalid=0; s_awaddr=s_awaddr ^ 32'hfffffffc;
          end
        end
        begin
          if(cut!=1) begin
            if(n%3==2) repeat(23) @(negedge clk);
            s_wvalid=1;
            do @(posedge clk); while(s_wready!==1'b1);
            @(negedge clk); s_wvalid=0; s_wdata=~s_wdata; s_wstrb=~s_wstrb;
          end
        end
      join
    end else begin
      s_arvalid=1;
      do @(posedge clk); while(s_arready!==1'b1);
      @(negedge clk); s_arvalid=0; s_araddr=s_araddr ^ 32'hfffffffc;
    end
    if(cut==1 || cut==2) begin
      repeat(19) @(negedge clk);
      reset_bus();
      return;
    end
    do @(posedge clk); while(psel!==1'b1);
    @(negedge clk);
    prdata=~value; pslverr=!error;
    delay_count=(n%2==0)?2:21;
    repeat(delay_count) @(negedge clk);
    if(cut==3) begin reset_bus(); return; end
    pready=1; prdata=value; pslverr=error;
    @(negedge clk);
    pready=0; prdata=~value; pslverr=!error;
    do @(posedge clk); while((wr?s_bvalid:s_rvalid)!==1'b1);
    @(negedge clk);
    repeat(20) @(negedge clk);
    if(cut==4) begin reset_bus(); return; end
    s_bready=wr; s_rready=!wr;
    @(negedge clk);
    s_bready=0; s_rready=0;
    repeat(2) @(negedge clk);
  endtask
  initial begin
    reset_bus();
    for(int i=0;i<48;i++) begin
      request(i,1,0);
      request(i+48,0,0);
    end
    request(96,1,1); request(97,1,2);
    request(98,1,3); request(99,0,3);
    request(100,1,4); request(101,0,4);
    request(102,0,0); request(103,1,0);
    $display("CAPTURE_DONE");
    $finish;
  end
endmodule

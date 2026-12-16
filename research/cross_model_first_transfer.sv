// Independent pin monitor for one successful transfer following each reset.
// Drive on falling edges, sample on rising edges before nonblocking updates.
module first_transfer;
  logic clk=0, rst_n=0, hsel=1, hwrite=0, pready=0, pslverr=0;
  logic [1:0] htrans=0;
  logic [2:0] hsize=2;
  logic [31:0] haddr=0, hwdata=0, prdata=0;
  wire hreadyout,hresp,psel,penable,pwrite;
  wire [31:0] hrdata,paddr,pwdata;
  wire [3:0] pstrb;
  wire [2:0] pprot;
  bridge dut(.*);
  always #5 clk=~clk;
  integer cases=0, mode;
  logic [31:0] pattern;

  task automatic one(input integer gap, input integer waits, input integer word_index, input bit wr);
    integer phase, remaining, cycles, accepted_at;
    logic [31:0] local_addr, payload;
    string category;
    begin : sample
      local_addr=4*word_index;
      payload=pattern ^ local_addr;
      @(negedge clk);
      rst_n=0; hwrite=wr; htrans=0; pready=0; haddr=32'h3ffc+local_addr;
      hwdata=~payload; prdata=0;
      repeat(2) @(negedge clk);
      if ({psel,penable,hreadyout}!==3'b001) begin
        $display("CASE %0d %0d %0d %0d reset_output",gap,waits,word_index,wr);
        cases=cases+1;
        disable sample;
      end
      rst_n=1;
      repeat(gap) begin
        @(posedge clk);
        if ({psel,penable}!==2'b00) $fatal(1,"spurious request");
        @(negedge clk);
      end
      htrans=2; phase=0; remaining=waits; category="pending";
      begin : check
        for(cycles=0;cycles<36;cycles=cycles+1) begin
          @(posedge clk);
          if (phase==0) begin
            if ({psel,penable}!==2'b00) begin category="unexpected_setup";disable check;end
            if (hreadyout===1) begin phase=1; accepted_at=cycles; end
            else if(cycles==2) begin category="no_accept";disable check;end
          end else if(phase==1) begin
            if (psel===1 && penable===0) phase=2;
            else if (psel!==0 || penable!==0) begin category="bad_setup";disable check;end
            if (hreadyout!==0) begin category="early_response";disable check;end
          end else if(phase==2) begin
            if ({psel,penable}!==2'b11) begin category="bad_access";disable check;end
            if (pready) phase=3;
            else begin
              if (hreadyout!==0) begin category="early_response";disable check;end
              remaining=remaining-1;
            end
          end else if ({psel,penable}!==2'b00) begin category="reissue";disable check;end
          if(psel) begin
            if(paddr!==local_addr) begin category="local_address";disable check;end
            if(pwrite!==wr || pstrb!==(wr?4'hf:4'h0) || (wr && pwdata!==payload))
              begin category="payload";disable check;end
          end
          if (phase>0 && cycles>accepted_at+32) begin category="late_response";disable check;end
          if (phase>0 && hresp!==0) begin category="response";disable check;end
          if(phase==3 && hreadyout===1) begin
            if(hresp!==0 || (!wr && hrdata!==payload)) begin category="response";disable check;end
            category="pass";disable check;
          end
          @(negedge clk);
          if(phase>0) begin htrans=0; haddr='0; hwdata=payload; end
          pready=(phase==2 && remaining==0);
          prdata=pready ? payload : ~payload;
        end
        category="missing_completion";
      end
      if (category=="pass") begin
        @(negedge clk); pready=0;
        repeat(3) begin
          @(posedge clk);
          if ({psel,penable}!==2'b00) category="reissue";
        end
      end
      $display("CASE %0d %0d %0d %0d %s",gap,waits,word_index,wr,category);
      cases=cases+1;
    end
  endtask

  initial begin
    if (!$value$plusargs("mode=%d",mode) || mode<0 || mode>2) $fatal;
    pattern = mode==0 ? 32'hde3700af : mode==1 ? 32'h07125ea6 : 32'hfebc0019;
    for(integer gap=0;gap<=2;gap=gap+1)
      for(integer wait_mode=0;wait_mode<=2;wait_mode=wait_mode+1)
        for(integer i=0;i<(mode==0 ? 3 : 15);i=i+1)
          for(integer w=0;w<2;w=w+1)
            one(gap,mode==2 ? 2*wait_mode+1 : wait_mode==2 ? 7 : wait_mode,
                mode==0 && i==2 ? 14 : i,w[0]);
    if(cases!=(mode==0 ? 54 : 270)) $fatal;
    $display("COMPLETE");
    $finish;
  end
  initial #200000 $fatal;
endmodule

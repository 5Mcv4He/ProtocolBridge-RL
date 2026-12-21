module monitor;
  reg [WIDTH:0] rows [0:COUNT-1];
  reg [WIDTH-1:0] stimulus;
  reg clk, alarm;
  wire bad;
  checker_dut dut(clk,PORTS,bad);
  integer i;
  initial begin
    $readmemb("input.mem",rows);
    clk=0;
    for(i=0;i<COUNT;i=i+1) begin
      {stimulus,alarm}=rows[i];
      #5 clk=1;
      #2;
      if (alarm !== bad) begin
        $display("DIFF %0d alarm %b %b",i,alarm,bad);
        $finish;
      end
      #3 clk=0;
    end
    $display("COMPLETE COUNT");
    $finish;
  end
endmodule

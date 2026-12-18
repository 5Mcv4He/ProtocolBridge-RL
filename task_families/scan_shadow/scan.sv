module monitor;
 reg [75:0] rows [0:N_ROWS-1];
 reg clk, rst, compact, pin, choose, host_we, host_sel;
 reg [1:0] phase,op;
 reg [15:0] mask,host_data;
 wire valid, serial;
 wire [15:0] a,b;
 reg [33:0] expected;
 integer i;
 target u(clk,rst,compact,phase,op,pin,choose,mask,host_we,host_sel,host_data,valid,serial,a,b);
 initial begin
  $readmemb("input.mem",rows);
  clk=0;
  for(i=0;i<N_ROWS;i=i+1) begin
   {rst,compact,phase,op,pin,choose,mask,host_we,host_sel,host_data,expected}=rows[i];
   #5 clk=1;
   #2;
   if ({valid,serial}!==expected[33:32]) begin
    $display("DIFF %0d readback %b %b",i,expected[33:32],{valid,serial});
    $finish;
   end
   if ({a,b}!==expected[31:0]) begin
    $display("DIFF %0d registers %b %b",i,expected[31:0],{a,b});
    $finish;
   end
   #3 clk=0;
  end
  $display("COMPLETE N_ROWS"); $finish;
 end
endmodule

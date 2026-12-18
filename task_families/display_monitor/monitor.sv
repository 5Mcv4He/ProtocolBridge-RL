module monitor;
 reg [61:0] rows [0:N_ROWS-1];
 reg clk,rst,ce,wide,sv,sh,se,known,dv,dh,de;
 reg [23:0] src,dst;
 reg [3:0] expected;
 wire [2:0] bad;
 wire fresh;
 integer i;
 checker_dpi u(clk,rst,ce,wide,sv,sh,se,src,known,dv,dh,de,dst,bad,fresh);
 initial begin
  $readmemb("input.mem",rows);
  clk=0;
  for(i=0;i<N_ROWS;i=i+1) begin
   {rst,ce,wide,sv,sh,se,src,known,dv,dh,de,dst,expected}=rows[i];
   #5 clk=1;
   #2;
   if ({bad,fresh}!==expected) begin
    $display("DIFF %0d alarm %b %b",i,expected,{bad,fresh});
    $finish;
   end
   #3 clk=0;
  end
  $display("COMPLETE N_ROWS"); $finish;
 end
endmodule

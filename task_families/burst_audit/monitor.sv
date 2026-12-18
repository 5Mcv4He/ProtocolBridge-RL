module monitor;
 reg [87:0] rows [0:N_ROWS-1];
 reg clk,rst,flush,clear,wc,wa,wv,rc,ra,rv;
 reg [31:0] wd,rd;
 reg [3:0] mask;
 wire writing,reading,seen;
 wire [3:0] checked,wrong;
 reg [10:0] expected;
 integer i;
 witness u(clk,rst,flush,clear,wc,wa,wv,wd,mask,rc,ra,rv,rd,writing,reading,checked,wrong,seen);
 initial begin
  $readmemb("input.mem",rows);
  clk=0;
  for(i=0;i<N_ROWS;i=i+1) begin
   {rst,flush,clear,wc,wa,wv,wd,mask,rc,ra,rv,rd,expected}=rows[i];
   #5 clk=1;
   #2;
   if ({writing,reading,checked,wrong,seen}!==expected) begin
    $display("DIFF %0d result %b %b",i,expected,{writing,reading,checked,wrong,seen});
    $finish;
   end
   #3 clk=0;
  end
  $display("COMPLETE N_ROWS"); $finish;
 end
endmodule

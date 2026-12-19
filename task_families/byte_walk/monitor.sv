module monitor;
 reg [109:0] rows [0:N_ROWS-1];
 reg clk,rst,req,wr,ready,err;
 reg [7:0] addr,rd;
 reg [31:0] data;
 reg [3:0] keep;
 reg [52:0] expected;
 wire sel,en,we,done,failed;
 wire [7:0] pa,pd;
 wire [31:0] result;
 wire [52:0] observed={sel,en,we,pa,pd,done,failed,result};
 integer i;
 walk u(clk,rst,req,wr,addr,data,keep,ready,err,rd,sel,en,we,pa,pd,done,failed,result);
 initial begin
  $readmemb("input.mem",rows);
  clk=0;
  for(i=0;i<N_ROWS;i=i+1) begin
   {rst,req,wr,addr,data,keep,ready,err,rd,expected}=rows[i];
   #5 clk=1;
   #2;
   if (observed!==expected) begin
    $display("DIFF %0d pins %b %b",i,expected,observed);
    $finish;
   end
   #3 clk=0;
  end
  $display("COMPLETE N_ROWS"); $finish;
 end
endmodule

module monitor;
 reg [66:0] rows [0:N_ROWS-1];
 reg clk,rst,abort,valid,first,ack,check_seed;
 reg [7:0] din;
 reg [15:0] crc_next;
 wire [15:0] crc_in;
 wire busy,done,pending;
 wire [1:0] bad;
 wire [31:0] geometry;
 reg [52:0] expected;
 integer i,j;
 discovery u(clk,rst,abort,valid,first,ack,din,crc_next,crc_in,busy,done,bad,pending,geometry);
 always @* begin
  crc_next=crc_in;
  for(j=7;j>=0;j=j-1)
   crc_next=(crc_next<<1)^((crc_next[15]^din[j]) ? 16'h8005 : 16'h0);
 end
 initial begin
  $readmemb("input.mem",rows);
  clk=0;
  for(i=0;i<N_ROWS;i=i+1) begin
   {rst,abort,valid,first,ack,din,check_seed,expected}=rows[i];
   #4;
   if (check_seed && crc_in!==expected[52:37]) begin
    $display("DIFF %0d seed %b %b",i,expected[52:37],crc_in);
    $finish;
   end
   #1 clk=1;
   #2;
   if ({busy,done,bad,pending,geometry}!==expected[36:0]) begin
    $display("DIFF %0d result %b %b",i,expected[36:0],{busy,done,bad,pending,geometry});
    $finish;
   end
   #3 clk=0;
  end
  $display("COMPLETE N_ROWS"); $finish;
 end
endmodule

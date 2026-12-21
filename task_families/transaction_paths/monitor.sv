module monitor;
reg clk;
reg [ROW_WIDTH-1:0] rows [0:TOTAL-1];
reg [DRIVE_WIDTH-1:0] stimulus;
reg [ANSWER_WIDTH-1:0] answer;
wire [ANSWER_WIDTH-1:0] actual;
target device(clk, CONNECT);
integer i;
initial begin
  clk=0;
  $readmemb("input.mem",rows);
  for(i=0;i<TOTAL;i=i+1) begin
    {stimulus,answer}=rows[i];
    #4;
    if(answer!==actual) begin
      $display("DIFF %0d pins %b %b",i,answer,actual);
      $finish;
    end
    #1 clk=1; #5 clk=0;
  end
  $display("COMPLETE TOTAL");
  $finish;
end
endmodule

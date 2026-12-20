module monitor;
  reg [ROW_BITS-1:0] rows [0:COUNT-1];
  reg clk;
  reg [INPUT_BITS-1:0] driven;
  reg [OUTPUT_BITS-1:0] expected, previous, altered, observed;
  wire [OUTPUT_BITS-1:0] produced;
  reg alarm;
  wire bad;
  DEVICE
  integer i;
  initial begin
    $readmemb("input.mem",rows);
    clk=0;
    observed=0;
    for(i=0;i<COUNT;i=i+1) begin
      {driven, expected, altered, alarm}=rows[i];
      #3;
      BEFORE
      #2 clk=1;
      #1 observed=altered;
      #2;
      AFTER
      previous=expected;
      #2 clk=0;
    end
    $display("COMPLETE COUNT");
    $finish;
  end
endmodule

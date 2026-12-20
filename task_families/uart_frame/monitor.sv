module monitor;
  reg [14:0] rows [0:N_ROWS-1];
  reg clk,rst_n,valid;
  reg [7:0] data;
  reg [1:0] pins,observed,new_obs;
  reg bad;
  wire [1:0] produced;
  wire alarm;
  DEVICE
  integer i;
  initial begin
    $readmemb("input.mem",rows);
    clk=0;
    observed=0;
    for(i=0;i<N_ROWS;i=i+1) begin
      {rst_n,valid,data,pins,new_obs,bad}=rows[i];
      #3;
      BEFORE
      #2 clk=1;
      #1 observed=new_obs;
      #1 observed=new_obs;
      #1;
      AFTER
      #2 clk=0;
    end
    $display("COMPLETE N_ROWS");
    $finish;
  end
endmodule

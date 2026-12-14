module register_checker(input logic clk,rst_n,event_valid,is_write,
 input logic [3:0] address,input logic [7:0] write_data,read_data,
 output logic error);
  logic [7:0] state [0:15];
  integer i;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      error <= 1'b0;
      for (i = 0; i < 16; i = i + 1)
        state[i] <= 8'hFF;
    end else if (event_valid) begin
      if (is_write)
        state[address] <= state[address] & ~write_data;
      else if (!error && (read_data != state[address]))
        error <= 1'b1;
    end
  end
endmodule

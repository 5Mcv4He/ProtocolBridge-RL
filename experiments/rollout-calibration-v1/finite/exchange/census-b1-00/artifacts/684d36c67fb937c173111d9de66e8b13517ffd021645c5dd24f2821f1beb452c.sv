module fifo_checker(
  input  logic       clk,
  input  logic       rst_n,
  input  logic       push,
  input  logic       pop,
  input  logic [7:0] push_id,
  input  logic [7:0] pop_id,
  output logic       error
);
  logic       valid;
  logic [7:0] head_id;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      valid   <= 1'b0;
      head_id <= 8'd0;
      error   <= 1'b0;
    end else if (!error) begin
      if (pop) begin
        if (!valid || (pop_id != head_id)) begin
          error <= 1'b1;
        end else if (push) begin
          head_id <= push_id;
        end else begin
          valid <= 1'b0;
        end
      end else if (push) begin
        if (valid) begin
          error <= 1'b1;
        end else begin
          valid   <= 1'b1;
          head_id <= push_id;
        end
      end
    end
  end
endmodule

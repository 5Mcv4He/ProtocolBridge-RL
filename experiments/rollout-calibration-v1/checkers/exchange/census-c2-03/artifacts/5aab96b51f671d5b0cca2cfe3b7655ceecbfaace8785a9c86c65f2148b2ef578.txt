module fifo_checker (
  input  logic       clk,
  input  logic       rst_n,
  input  logic       push,
  input  logic       pop,
  input  logic [7:0] push_id,
  input  logic [7:0] pop_id,
  output logic       error
);

  logic       occupied;
  logic [7:0] head_id;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      error    <= 1'b0;
      occupied <= 1'b0;
      head_id  <= 8'h00;
    end else if (error) begin
      error <= 1'b1;
    end else if (pop && (!occupied || (pop_id != head_id))) begin
      error <= 1'b1;
    end else if (push && occupied && !pop) begin
      error <= 1'b1;
    end else begin
      error <= 1'b0;

      if (push && pop)
        head_id <= push_id;
      else if (push) begin
        occupied <= 1'b1;
        head_id  <= push_id;
      end else if (pop)
        occupied <= 1'b0;
    end
  end

endmodule

module fifo_checker(input logic clk,rst_n,push,pop,
 input logic [7:0] push_id,pop_id,output logic error);
  logic [7:0] head_id;
  logic full;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      error   <= 1'b0;
      head_id <= 8'd0;
      full    <= 1'b0;
    end else if (!error) begin
      if (pop) begin
        if (!full || (pop_id != head_id)) begin
          error <= 1'b1;
        end else if (push) begin
          head_id <= push_id;
        end else begin
          full <= 1'b0;
        end
      end else if (push) begin
        if (full) begin
          error <= 1'b1;
        end else begin
          head_id <= push_id;
          full    <= 1'b1;
        end
      end
    end
  end
endmodule

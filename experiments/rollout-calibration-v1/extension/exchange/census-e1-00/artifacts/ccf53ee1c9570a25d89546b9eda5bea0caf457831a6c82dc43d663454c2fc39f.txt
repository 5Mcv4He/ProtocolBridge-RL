module fifo_checker(input logic clk,rst_n,push,pop,
 input logic [7:0] push_id,pop_id,output logic error);
  logic [7:0] q0, q1, q2, q3, q4;
  logic [2:0] count;
  logic [2:0] next_count;

  always_comb begin
    if (pop)
      next_count = count - 3'd1;
    else
      next_count = count;
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      q0    <= 8'd0;
      q1    <= 8'd0;
      q2    <= 8'd0;
      q3    <= 8'd0;
      q4    <= 8'd0;
      count <= 3'd0;
      error <= 1'b0;
    end else if (error) begin
      error <= 1'b1;
    end else if (pop && (count == 3'd0)) begin
      error <= 1'b1;
    end else if (push && !pop && (count == 3'd5)) begin
      error <= 1'b1;
    end else if (pop && (pop_id != q0)) begin
      error <= 1'b1;
    end else begin
      error <= 1'b0;

      if (pop) begin
        q0    <= q1;
        q1    <= q2;
        q2    <= q3;
        q3    <= q4;
        q4    <= 8'd0;
        count <= count - 3'd1;
      end

      if (push) begin
        case (next_count)
          3'd0: q0 <= push_id;
          3'd1: q1 <= push_id;
          3'd2: q2 <= push_id;
          3'd3: q3 <= push_id;
          default: q4 <= push_id;
        endcase
        if (!pop)
          count <= count + 3'd1;
      end
    end
  end
endmodule

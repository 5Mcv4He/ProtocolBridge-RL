module fifo_checker(
 input logic clk,rst_n,push,pop,
 input logic [7:0] push_id,pop_id,
 output logic error
);
  logic [7:0] q0,q1,q2,q3,q4;
  logic [2:0] count;
  always_ff @(posedge clk) begin
    if (!rst_n) begin
      count <= 3'd0;
      error <= 1'b0;
    end else if (!error) begin
      if (pop && count == 3'd0)
        error <= 1'b1;
      else if (push && !pop && count == 3'd5)
        error <= 1'b1;
      else if (pop && pop_id != q0)
        error <= 1'b1;
      else if (pop && push) begin
        q0 <= q1;
        q1 <= q2;
        q2 <= q3;
        q3 <= q4;
        case (count)
          3'd1: q0 <= push_id;
          3'd2: q1 <= push_id;
          3'd3: q2 <= push_id;
          3'd4: q3 <= push_id;
          default: q4 <= push_id;
        endcase
      end else if (pop) begin
        q0 <= q1;
        q1 <= q2;
        q2 <= q3;
        q3 <= q4;
        count <= count - 3'd1;
      end else if (push) begin
        case (count)
          3'd0: q0 <= push_id;
          3'd1: q1 <= push_id;
          3'd2: q2 <= push_id;
          3'd3: q3 <= push_id;
          default: q4 <= push_id;
        endcase
        count <= count + 3'd1;
      end
    end
  end
endmodule

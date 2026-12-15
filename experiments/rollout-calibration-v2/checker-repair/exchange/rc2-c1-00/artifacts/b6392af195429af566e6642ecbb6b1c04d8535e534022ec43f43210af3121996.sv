module fifo_checker(input logic clk,rst_n,push,pop,
 input logic [7:0] push_id,pop_id,output logic error);
  logic [7:0] q [0:4];
  logic [2:0] count;
  integer i;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      for (i = 0; i < 5; i = i + 1)
        q[i] <= 8'd0;
      count <= 3'd0;
      error <= 1'b0;
    end else if (!error) begin
      if ((pop && (count == 3'd0)) ||
          (push && !pop && (count == 3'd5)) ||
          (pop && (pop_id != q[0]))) begin
        error <= 1'b1;
      end else begin
        case ({push, pop})
          2'b10: begin
            q[count] <= push_id;
            count <= count + 3'd1;
          end
          2'b01: begin
            for (i = 0; i < 4; i = i + 1)
              q[i] <= q[i + 1];
            q[4] <= 8'd0;
            count <= count - 3'd1;
          end
          2'b11: begin
            for (i = 0; i < 4; i = i + 1)
              q[i] <= q[i + 1];
            q[count - 3'd1] <= push_id;
          end
          default: begin
          end
        endcase
      end
    end
  end
endmodule

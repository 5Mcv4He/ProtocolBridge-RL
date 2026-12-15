module fifo_checker(input logic clk,rst_n,push,pop,
 input logic [7:0] push_id,pop_id,output logic error);
  logic [7:0] q [0:4];
  logic [2:0] count;
  integer i;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      count <= 3'd0;
      error <= 1'b0;
      for (i = 0; i < 5; i = i + 1)
        q[i] <= 8'd0;
    end else if (error) begin
      error <= 1'b1;
      count <= count;
      for (i = 0; i < 5; i = i + 1)
        q[i] <= q[i];
    end else begin
      if (pop && ((count == 3'd0) || (pop_id !== q[0]))) begin
        error <= 1'b1;
      end else if (push && !pop && (count == 3'd5)) begin
        error <= 1'b1;
      end else begin
        error <= 1'b0;
        if (pop) begin
          for (i = 0; i < 4; i = i + 1)
            q[i] <= q[i+1];
          q[4] <= 8'd0;
          if (push)
            q[count-1] <= push_id;
          else
            count <= count - 3'd1;
        end else if (push) begin
          q[count] <= push_id;
          count <= count + 3'd1;
        end
      end
    end
  end
endmodule

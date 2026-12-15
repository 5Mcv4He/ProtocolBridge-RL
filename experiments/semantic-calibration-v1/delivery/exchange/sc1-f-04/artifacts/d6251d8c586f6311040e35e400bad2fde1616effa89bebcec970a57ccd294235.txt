module fifo_checker(input logic clk,rst_n,push,pop,
 input logic [7:0] push_id,pop_id,output logic error);
  logic [7:0] fifo [0:4];
  logic [2:0] count;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      fifo[0] <= 8'd0;
      fifo[1] <= 8'd0;
      fifo[2] <= 8'd0;
      fifo[3] <= 8'd0;
      fifo[4] <= 8'd0;
      count <= 3'd0;
      error <= 1'b0;
    end else if (!error) begin
      if (pop && ((count == 3'd0) || (pop_id != fifo[0]))) begin
        error <= 1'b1;
      end else if (push && (count == 3'd5) && !pop) begin
        error <= 1'b1;
      end else begin
        if (pop) begin
          fifo[0] <= fifo[1];
          fifo[1] <= fifo[2];
          fifo[2] <= fifo[3];
          fifo[3] <= fifo[4];
          if (push) begin
            fifo[count - 3'd1] <= push_id;
            count <= count;
          end else begin
            count <= count - 3'd1;
          end
        end else if (push) begin
          fifo[count] <= push_id;
          count <= count + 3'd1;
        end
      end
    end
  end
endmodule

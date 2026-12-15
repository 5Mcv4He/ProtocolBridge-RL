module fifo_checker(
  input  logic       clk,
  input  logic       rst_n,
  input  logic       push,
  input  logic       pop,
  input  logic [7:0] push_id,
  input  logic [7:0] pop_id,
  output logic       error
);

  logic [7:0] fifo [0:4];
  logic [2:0] count;

  integer i;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      count <= 3'd0;
      error <= 1'b0;
      for (i = 0; i < 5; i = i + 1)
        fifo[i] <= 8'h00;
    end else if (!error) begin
      if (pop && (count == 3'd0)) begin
        error <= 1'b1;
      end else if (push && !pop && (count == 3'd5)) begin
        error <= 1'b1;
      end else if (pop && (pop_id != fifo[0])) begin
        error <= 1'b1;
      end else begin
        error <= 1'b0;

        if (pop) begin
          for (i = 0; i < 4; i = i + 1)
            fifo[i] <= fifo[i + 1];
          if (push) begin
            fifo[count - 3'd1] <= push_id;
          end else begin
            fifo[count - 3'd1] <= 8'h00;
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

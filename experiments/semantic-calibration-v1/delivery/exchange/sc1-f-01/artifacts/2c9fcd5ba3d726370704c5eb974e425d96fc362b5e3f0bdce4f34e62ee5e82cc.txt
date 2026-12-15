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
  logic [2:0] i;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      count <= 3'd0;
      error <= 1'b0;
      for (i = 0; i < 5; i = i + 1)
        fifo[i] <= 8'd0;
    end else if (!error) begin
      if (pop && (count == 3'd0)) begin
        error <= 1'b1;
      end else if (pop && (pop_id != fifo[0])) begin
        error <= 1'b1;
      end else if (push && !pop && (count == 3'd5)) begin
        error <= 1'b1;
      end else begin
        case ({push, pop})
          2'b10: begin
            fifo[count] <= push_id;
            count <= count + 3'd1;
          end

          2'b01: begin
            for (i = 0; i < 4; i = i + 1)
              fifo[i] <= fifo[i+1];
            fifo[4] <= 8'd0;
            count <= count - 3'd1;
          end

          2'b11: begin
            for (i = 0; i < 4; i = i + 1)
              fifo[i] <= fifo[i+1];
            fifo[count-3'd1] <= push_id;
          end

          default: begin
          end
        endcase
      end
    end
  end

endmodule

module fifo_checker(
  input  logic       clk,
  input  logic       rst_n,
  input  logic       push,
  input  logic       pop,
  input  logic [7:0] push_id,
  input  logic [7:0] pop_id,
  output logic       error
);

  logic [7:0] queue [0:4];
  logic [2:0] count;
  logic [2:0] i;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      count <= 3'd0;
      error <= 1'b0;
    end else if (!error) begin
      if (pop && (count == 3'd0)) begin
        error <= 1'b1;
      end else if (push && !pop && (count == 3'd5)) begin
        error <= 1'b1;
      end else if (pop && (pop_id != queue[0])) begin
        error <= 1'b1;
      end else begin
        if (pop) begin
          for (i = 0; i < 4; i = i + 1)
            queue[i] <= queue[i + 1];
        end

        if (push) begin
          if (pop) begin
            queue[count - 3'd1] <= push_id;
          end else begin
            queue[count] <= push_id;
          end
        end

        case ({push, pop})
          2'b10: count <= count + 3'd1;
          2'b01: count <= count - 3'd1;
          default: count <= count;
        endcase
      end
    end
  end

endmodule

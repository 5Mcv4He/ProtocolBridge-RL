module fifo_checker(
  input  logic       clk,
  input  logic       rst_n,
  input  logic       push,
  input  logic       pop,
  input  logic [7:0] push_id,
  input  logic [7:0] pop_id,
  output logic       error
);
  localparam logic [2:0] DEPTH = 3'd5;

  logic [2:0] count;
  logic [7:0] fifo [0:4];

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      count <= 3'd0;
      error <= 1'b0;
      fifo[0] <= 8'h00;
      fifo[1] <= 8'h00;
      fifo[2] <= 8'h00;
      fifo[3] <= 8'h00;
      fifo[4] <= 8'h00;
    end else if (!error) begin
      if (pop && (count == 3'd0)) begin
        error <= 1'b1;
      end else if (pop && (pop_id != fifo[0])) begin
        error <= 1'b1;
      end else if (push && !pop && (count == DEPTH)) begin
        error <= 1'b1;
      end else begin
        case ({push, pop})
          2'b11: begin
            // Retire the old head and append at the unchanged count.
            case (count)
              3'd1: fifo[0] <= push_id;
              3'd2: begin
                fifo[0] <= fifo[1];
                fifo[1] <= push_id;
              end
              3'd3: begin
                fifo[0] <= fifo[1];
                fifo[1] <= fifo[2];
                fifo[2] <= push_id;
              end
              3'd4: begin
                fifo[0] <= fifo[1];
                fifo[1] <= fifo[2];
                fifo[2] <= fifo[3];
                fifo[3] <= push_id;
              end
              3'd5: begin
                fifo[0] <= fifo[1];
                fifo[1] <= fifo[2];
                fifo[2] <= fifo[3];
                fifo[3] <= fifo[4];
                fifo[4] <= push_id;
              end
              default: begin end
            endcase
          end

          2'b10: begin
            case (count)
              3'd0: fifo[0] <= push_id;
              3'd1: fifo[1] <= push_id;
              3'd2: fifo[2] <= push_id;
              3'd3: fifo[3] <= push_id;
              3'd4: fifo[4] <= push_id;
              default: begin end
            endcase
            count <= count + 3'd1;
          end

          2'b01: begin
            fifo[0] <= fifo[1];
            fifo[1] <= fifo[2];
            fifo[2] <= fifo[3];
            fifo[3] <= fifo[4];
            fifo[4] <= 8'h00;
            count <= count - 3'd1;
          end

          default: begin
            count <= count;
          end
        endcase
      end
    end
  end
endmodule

module fifo_checker(
  input  logic       clk,
  input  logic       rst_n,
  input  logic       push,
  input  logic       pop,
  input  logic [7:0] push_id,
  input  logic [7:0] pop_id,
  output logic       error
);
  logic [7:0] id0, id1, id2, id3, id4;
  logic [2:0] count;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      count <= 3'd0;
      id0   <= 8'd0;
      id1   <= 8'd0;
      id2   <= 8'd0;
      id3   <= 8'd0;
      id4   <= 8'd0;
      error <= 1'b0;
    end else if (!error) begin
      if (pop && (count == 3'd0)) begin
        error <= 1'b1;
      end else if (push && !pop && (count == 3'd5)) begin
        error <= 1'b1;
      end else if (pop && (pop_id != id0)) begin
        error <= 1'b1;
      end else begin
        error <= 1'b0;

        if (push && pop) begin
          case (count)
            3'd1: begin id0 <= push_id; end
            3'd2: begin id0 <= id1; id1 <= push_id; end
            3'd3: begin id0 <= id1; id1 <= id2; id2 <= push_id; end
            3'd4: begin id0 <= id1; id1 <= id2; id2 <= id3; id3 <= push_id; end
            3'd5: begin id0 <= id1; id1 <= id2; id2 <= id3; id3 <= id4; id4 <= push_id; end
            default: begin end
          endcase
        end else if (push) begin
          case (count)
            3'd0: begin id0 <= push_id; count <= 3'd1; end
            3'd1: begin id1 <= push_id; count <= 3'd2; end
            3'd2: begin id2 <= push_id; count <= 3'd3; end
            3'd3: begin id3 <= push_id; count <= 3'd4; end
            3'd4: begin id4 <= push_id; count <= 3'd5; end
            default: begin end
          endcase
        end else if (pop) begin
          case (count)
            3'd1: begin count <= 3'd0; end
            3'd2: begin id0 <= id1; count <= 3'd1; end
            3'd3: begin id0 <= id1; id1 <= id2; count <= 3'd2; end
            3'd4: begin id0 <= id1; id1 <= id2; id2 <= id3; count <= 3'd3; end
            3'd5: begin id0 <= id1; id1 <= id2; id2 <= id3; id3 <= id4; count <= 3'd4; end
            default: begin end
          endcase
        end
      end
    end
  end
endmodule

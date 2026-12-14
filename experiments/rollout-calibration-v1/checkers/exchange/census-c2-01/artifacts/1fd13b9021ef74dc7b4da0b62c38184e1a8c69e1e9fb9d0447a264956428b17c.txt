module fifo_checker(input logic clk,rst_n,push,pop,
 input logic [7:0] push_id,pop_id,output logic error);

  logic       valid;
  logic [7:0] head_id;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      valid   <= 1'b0;
      head_id <= 8'b0;
      error   <= 1'b0;
    end else if (!error) begin
      if (pop && (!valid || (pop_id != head_id))) begin
        error <= 1'b1;
      end else if (push && valid && !pop) begin
        error <= 1'b1;
      end else begin
        case ({push, pop})
          2'b10: begin
            valid   <= 1'b1;
            head_id <= push_id;
          end
          2'b01: begin
            valid <= 1'b0;
          end
          2'b11: begin
            valid   <= 1'b1;
            head_id <= push_id;
          end
          default: begin
          end
        endcase
      end
    end
  end

endmodule

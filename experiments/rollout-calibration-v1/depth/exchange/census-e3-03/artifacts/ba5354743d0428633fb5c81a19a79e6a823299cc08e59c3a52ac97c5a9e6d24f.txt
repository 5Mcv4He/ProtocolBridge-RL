module fifo_checker(input logic clk, rst_n, push, pop,
                     input logic [7:0] push_id, pop_id,
                     output logic error);
  logic [7:0] ids [0:4];
  logic [2:0] count;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      ids[0] <= 8'd0;
      ids[1] <= 8'd0;
      ids[2] <= 8'd0;
      ids[3] <= 8'd0;
      ids[4] <= 8'd0;
      count  <= 3'd0;
      error  <= 1'b0;
    end else if (!error) begin
      if ((pop && (count == 3'd0)) ||
          (push && !pop && (count == 3'd5)) ||
          (pop && (pop_id != ids[0]))) begin
        error <= 1'b1;
      end else begin
        case ({push, pop})
          2'b01: begin
            ids[0] <= ids[1];
            ids[1] <= ids[2];
            ids[2] <= ids[3];
            ids[3] <= ids[4];
            count  <= count - 3'd1;
          end
          2'b10: begin
            ids[count] <= push_id;
            count      <= count + 3'd1;
          end
          2'b11: begin
            ids[0] <= (count == 3'd1) ? push_id : ids[1];
            ids[1] <= (count == 3'd2) ? push_id : ids[2];
            ids[2] <= (count == 3'd3) ? push_id : ids[3];
            ids[3] <= (count == 3'd4) ? push_id : ids[4];
            ids[4] <= (count == 3'd5) ? push_id : ids[4];
          end
          default: begin
          end
        endcase
      end
    end
  end
endmodule

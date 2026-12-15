module fifo_checker(input logic clk,rst_n,push,pop,
 input logic [7:0] push_id,pop_id,output logic error);
  logic [7:0] queue [0:4];
  logic [2:0] count;
  logic illegal;
  integer i;

  always_comb begin
    illegal = 1'b0;
    if (rst_n) begin
      if (pop && (count == 0))
        illegal = 1'b1;
      else if (pop && (pop_id != queue[0]))
        illegal = 1'b1;
      else if (push && !pop && (count == 5))
        illegal = 1'b1;
    end
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      count <= 3'd0;
      error <= 1'b0;
    end else if (!error && !illegal) begin
      case ({push, pop})
        2'b01: begin
          for (i = 0; i < 4; i = i + 1)
            queue[i] <= queue[i + 1];
          count <= count - 1'b1;
        end
        2'b10: begin
          queue[count] <= push_id;
          count <= count + 1'b1;
        end
        2'b11: begin
          for (i = 0; i < 4; i = i + 1)
            queue[i] <= queue[i + 1];
          queue[count - 1'b1] <= push_id;
        end
        default: begin
          count <= count;
        end
      endcase
    end else if (!error) begin
      error <= 1'b1;
    end
  end
endmodule

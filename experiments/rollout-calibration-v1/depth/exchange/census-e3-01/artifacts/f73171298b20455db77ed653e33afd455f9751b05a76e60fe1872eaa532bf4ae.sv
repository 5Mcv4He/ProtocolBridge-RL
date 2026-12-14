module fifo_checker(input logic clk,rst_n,push,pop,
 input logic [7:0] push_id,pop_id,output logic error);
  logic [7:0] ids [0:4];
  logic [2:0] count;
  integer i;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      count <= 3'd0;
      error <= 1'b0;
      for (i = 0; i < 5; i = i + 1)
        ids[i] <= 8'd0;
    end else if (error) begin
      error <= 1'b1;
    end else if (pop && (count == 3'd0)) begin
      error <= 1'b1;
    end else if (push && !pop && (count == 3'd5)) begin
      error <= 1'b1;
    end else if (pop && (pop_id != ids[0])) begin
      error <= 1'b1;
    end else begin
      error <= 1'b0;
      if (pop) begin
        for (i = 0; i < 4; i = i + 1)
          ids[i] <= ids[i + 1];
        if (push)
          ids[count - 3'd1] <= push_id;
        else
          ids[4] <= 8'd0;
      end else if (push) begin
        ids[count] <= push_id;
      end

      case ({push, pop})
        2'b10: count <= count + 3'd1;
        2'b01: count <= count - 3'd1;
        default: count <= count;
      endcase
    end
  end
endmodule

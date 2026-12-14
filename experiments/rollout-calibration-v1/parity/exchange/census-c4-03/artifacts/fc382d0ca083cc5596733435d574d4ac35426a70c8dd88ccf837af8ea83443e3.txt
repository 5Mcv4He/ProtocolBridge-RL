module uart_tx(input logic clk,rst_n,valid,input logic [7:0] data,
               output logic ready,tx);
  logic [10:0] frame;
  logic [3:0] remaining,tick;

  assign ready = (remaining == 4'd0);
  assign tx = ready ? 1'b1 : frame[0];

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      frame <= '1;
      remaining <= 4'd0;
      tick <= 4'd0;
    end
    else if (ready) begin
      if (valid) begin
        frame <= {1'b1, ^data, data, 1'b0};
        remaining <= 4'd11;
        tick <= 4'd0;
      end
    end
    else if (tick == 4'd15) begin
      frame <= {1'b1, frame[10:1]};
      remaining <= remaining - 1'b1;
      tick <= 4'd0;
    end
    else begin
      tick <= tick + 1'b1;
    end
  end
endmodule

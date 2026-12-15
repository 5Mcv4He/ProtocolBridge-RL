module bridge(input wire clk, a, b, output reg y, z);
  always @(posedge clk) begin
    y <= a;
    z <= b;
  end
endmodule

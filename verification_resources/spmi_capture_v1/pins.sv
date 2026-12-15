`timescale 1ns/1ps
// Separate passive tap. Neither drives nor forces either VIP net.
module pb_pins(input wire sclk, sdata);
  always @(posedge sclk) $display("PB_UP %0t %b", $time, sdata);
  always @(negedge sclk) $display("PB_DOWN %0t %b", $time, sdata);
  always @(sdata) $display("PB_DATA %0t %b", $time, sdata);
endmodule
bind test_top pb_pins observer(sclk, sdata);

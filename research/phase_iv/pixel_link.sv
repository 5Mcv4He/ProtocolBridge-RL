// Compile as a laboratory crossover between display host and receiver.
// Supply +MASK=<hex> once at startup. Both endpoints are external interfaces.
module pixel_link(
  input wire vsync, hsync, de, shutdown, mode, pclk,
  input wire [23:0] data,
  output wire d_vsync, d_hsync, d_de, d_shutdown, d_mode, d_pclk,
  output wire [23:0] d_data
);
  reg [23:0] change;
  initial if (!$value$plusargs("MASK=%h",change)) $fatal;
  assign {d_vsync,d_hsync,d_de,d_shutdown,d_mode,d_pclk} =
         {vsync,hsync,de,shutdown,mode,pclk};
  assign d_data = data ^ (de ? change : 24'd0);
endmodule

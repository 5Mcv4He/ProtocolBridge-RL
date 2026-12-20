module target(input logic clk,rst_n,capture,take,clear_missed,
              output logic full, output logic [11:0] stamp, output logic missed);
// state
logic [11:0] ticks;
// behavior
always_ff @(posedge clk)
  if (!rst_n) begin ticks<=0; full<=0; stamp<=0; missed<=0; end
  else begin
    ticks <= ticks+1;
    if (clear_missed) missed <= 0;
    if (capture) begin
      stamp <= ticks;
      full <= 1;
      if (full && !take) missed <= 1;
    end
    if (take && !capture) full <= 0;
  end
endmodule

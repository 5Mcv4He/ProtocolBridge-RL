module target(input logic clk,rst_n,capture,take,clear_missed,
              output logic full, output logic [11:0] stamp, output logic missed);
logic [3:0] epoch;
logic [7:0] tick;
always_ff @(posedge clk) begin
  tick <= !rst_n ? 0 : tick+1;
  epoch <= !rst_n ? 0 : epoch+(&tick);
  full <= rst_n && (capture || (full && !take));
  missed <= rst_n && ((capture && full && !take) || (missed && !clear_missed));
  if (!rst_n) stamp<=0;
  else if (capture) stamp<={epoch,tick};
end
endmodule

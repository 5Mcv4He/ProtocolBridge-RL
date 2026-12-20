module target(input logic clk,rst_n,valid, input logic [7:0] sample_in,
              output logic out_valid, output logic [7:0] sample_out, output logic clipped);
// state
logic signed [7:0] p,q;
wire signed [7:0] x = sample_in;
integer total, base, rem, scaled;
// behavior
always_comb begin
  total = 5*x - 3*p + 2*q;
  base = total >>> 2;
  rem = total - (base*4);
  scaled = base + ((rem>2 || (rem==2 && base[0])) ? 1 : 0);
end
always_ff @(posedge clk)
  if (!rst_n) begin p<=0; q<=0; out_valid<=0; sample_out<=0; clipped<=0; end
  else begin
    out_valid<=valid;
    clipped<=0;
    if (valid) begin
      q<=p; p<=sample_in;
      if (scaled > 127) begin sample_out<=127; clipped<=1; end
      else if (scaled < -128) begin sample_out<=128; clipped<=1; end
      else sample_out<=scaled[7:0];
    end
  end
endmodule

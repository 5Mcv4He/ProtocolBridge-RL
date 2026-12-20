module target(input logic clk,rst_n,valid, input logic [7:0] sample_in,
              output logic out_valid, output logic [7:0] sample_out, output logic clipped);
integer a,b,sum,mag,frac,rounded;
always_comb begin
  sum = 5*(sample_in[7]?sample_in-256:sample_in)-3*a+2*b;
  mag = (sum<0) ? -sum : sum;
  frac = mag%4;
  rounded = mag/4;
  if (frac==3 || (frac==2 && mag[2])) rounded=rounded+1;
  if (sum<0) rounded=-rounded;
end
always_ff @(posedge clk) begin
  if (!rst_n) begin a<=0; b<=0; sample_out<=0; end
  else if (valid) begin
    b<=a; a<=sample_in[7]?sample_in-256:sample_in;
    sample_out<=rounded>127?127:rounded < -128 ? 128 : rounded;
  end
  clipped <= rst_n && valid && (rounded>127 || rounded < -128);
  out_valid <= rst_n && valid;
end
endmodule

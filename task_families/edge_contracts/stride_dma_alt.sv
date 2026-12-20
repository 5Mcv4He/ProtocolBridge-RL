module target(input logic clk,rst_n,start,cancel,ready, input logic [11:0] base,
              input logic [7:0] pitch, input logic [1:0] rows_m1, input logic [3:0] bytes_m1,
              output logic valid, output logic [11:0] address, output logic [3:0] mask, output logic done);
logic [11:0] base_q;
logic [7:0] stride;
logic [3:0] bytes_q;
logic [1:0] line, last_line, beat;
always_ff @(posedge clk) begin
  done <= 0;
  if (!rst_n || cancel) valid <= 0;
  else if (!valid && start) begin
    valid<=1; base_q<=base; line<=0; last_line<=rows_m1;
    beat<=0; stride<=pitch; bytes_q<=bytes_m1;
  end else if (valid && ready) begin
    if (beat < bytes_q[3:2]) beat<=beat+1;
    else if (line!=last_line) begin beat<=0; line<=line+1; end
    else begin valid<=0; done<=1; end
  end
end
assign address = valid ? base_q + line*stride + beat*4 : 0;
assign mask = !valid ? 0 : beat!=bytes_q[3:2] ? 15 : 15 >> (3-bytes_q[1:0]);
endmodule

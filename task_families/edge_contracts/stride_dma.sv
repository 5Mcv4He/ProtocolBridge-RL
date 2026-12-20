module target(input logic clk,rst_n,start,cancel,ready, input logic [11:0] base,
              input logic [7:0] pitch, input logic [1:0] rows_m1, input logic [3:0] bytes_m1,
              output logic valid, output logic [11:0] address, output logic [3:0] mask, output logic done);
// state
logic [11:0] line_base;
logic [7:0] pitch_q;
logic [1:0] rows;
logic [3:0] width_q, left_m1;
// behavior
always_ff @(posedge clk) begin
  done <= 0;
  if (!rst_n) begin valid<=0; address<=0; end
  else if (cancel) begin valid<=0; address<=0; end
  else if (!valid) begin
    if (start) begin
      valid<=1; line_base<=base; pitch_q<=pitch; address<=base;
      rows<=rows_m1; left_m1<=bytes_m1; width_q<=bytes_m1;
    end
  end else if (ready) begin
    if (left_m1>=4) begin address<=address+4; left_m1<=left_m1-4; end
    else if (rows!=0) begin
      rows<=rows-1; address<=line_base + pitch_q;
      line_base<=line_base + pitch_q; left_m1<=width_q;
    end else begin done<=1; valid<=0; address<=0; end
  end
end
assign mask = !valid ? 0 : left_m1>=3 ? 15 : (1<<(left_m1+1))-1;
endmodule

reg [5:0] pos;
reg [31:0] payload;
wire drive = pos >= 2 && pos <= 37;
wire expected = pos < 5 ? pos == 2 : pos == 37 ? ^payload : payload[pos-5];
always @(posedge clk) begin
  if (rst) begin
    pos <= 0; bad <= 0; payload <= 0;
  end else begin
    if (park) begin pos <= 1; payload <= value; end
    else if (pos != 0) pos <= pos == 38 ? 0 : pos + 1;
    bad <= (oe != drive) || (drive && data != expected);
  end
end

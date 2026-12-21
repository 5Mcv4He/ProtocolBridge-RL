reg [127:0] bank;
reg [7:0] saved;
reg [3:0] pos;
wire [6:0] offset = addr*8;
wire drive = pos != 0 && pos <= 10;
wire line = pos == 10 ? 0 : pos == 9 ? ~^saved : saved[8-pos];
always @(posedge clk) begin
  if (rst) begin
    bank <= 0; pos <= 0; saved <= 0; bad <= 0;
  end else begin
    if (wr) bank[offset+:8] <= value;
    if (rd) begin saved <= bank[offset+:8]; pos <= 1; end
    else if (pos != 0) pos <= pos == 11 ? 0 : pos + 1;
    bad <= (oe != drive) || (drive && data != line);
  end
end

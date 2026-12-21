reg [7:0] bank [0:15];
reg [15:0] written;
reg [9:0] serial, owners;
wire [7:0] readback = written[addr] ? bank[addr] : 8'd0;
always @(posedge clk) begin
  if (rst) begin
    written <= 0; owners <= 0; serial <= 0; bad <= 0;
  end else begin
    if (wr) begin written[addr] <= 1; bank[addr] <= value; end
    owners <= rd ? 10'h3ff : owners << 1;
    serial <= rd ? {readback,~^readback,1'b0} : serial << 1;
    bad <= (oe != owners[9]) || (owners[9] && serial[9] != data);
  end
end

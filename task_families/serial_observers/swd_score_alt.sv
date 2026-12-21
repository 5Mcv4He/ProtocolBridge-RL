reg [36:0] bits, owned;
always @(posedge clk) begin
  if (rst) begin bits <= 0; owned <= 0; bad <= 0; end
  else begin
    bad <= (oe != owned[0]) || (owned[0] && bits[0] != data);
    bits <= park ? {^value,value,4'b0010} : bits >> 1;
    owned <= park ? {36'hfffffffff,1'b0} : owned >> 1;
  end
end

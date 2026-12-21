reg target;
reg [3:0] left;
always @(posedge clk) begin
  if (rst) begin
    bad <= 0; target <= 0; left <= 0;
  end else if (fall8 || fall9) begin
    bad <= target != pull_low; target <= !fall9; left <= 10;
  end else begin
    bad <= left > 8 ? pull_low == target : left <= 1 && pull_low != target;
    if (left <= 8 && pull_low == target) left <= 0;
    else if (left != 0) left <= left - 1;
  end
end

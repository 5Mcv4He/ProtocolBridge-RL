reg [3:0] age;
reg accepted, goal;
always @(posedge clk) begin
  if (rst) begin
    age <= 15; goal <= 0; accepted <= 1; bad <= 0;
  end else if (fall8 || fall9) begin
    goal <= fall8; accepted <= 0; age <= 0;
    bad <= pull_low != goal;
  end else begin
    if (age < 15) age <= age + 1;
    if (age >= 2 && pull_low == goal) accepted <= 1;
    bad <= age < 2 ? pull_low == goal :
           (accepted || age >= 9) && pull_low != goal;
  end
end

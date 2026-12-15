module bitfold(input logic [7:0] data, output logic [3:0] result);
  logic [1:0] n01, n23, n45, n67;
  logic [2:0] lo, hi;

  always_comb begin
    n01 = {1'b0, data[0]} + {1'b0, data[1]};
    n23 = {1'b0, data[2]} + {1'b0, data[3]};
    n45 = {1'b0, data[4]} + {1'b0, data[5]};
    n67 = {1'b0, data[6]} + {1'b0, data[7]};
    lo  = {1'b0, n01} + {1'b0, n23};
    hi  = {1'b0, n45} + {1'b0, n67};
    result = {1'b0, lo} + {1'b0, hi};
  end
endmodule

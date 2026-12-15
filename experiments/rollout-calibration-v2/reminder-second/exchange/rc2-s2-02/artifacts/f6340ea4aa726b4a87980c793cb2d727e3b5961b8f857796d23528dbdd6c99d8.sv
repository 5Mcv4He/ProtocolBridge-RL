module bitfold(input logic [7:0] data, output logic [3:0] result);
  logic [1:0] pair0;
  logic [1:0] pair1;
  logic [1:0] pair2;
  logic [1:0] pair3;
  logic [2:0] half0;
  logic [2:0] half1;

  always_comb begin
    pair0 = {1'b0, data[0]} + {1'b0, data[1]};
    pair1 = {1'b0, data[2]} + {1'b0, data[3]};
    pair2 = {1'b0, data[4]} + {1'b0, data[5]};
    pair3 = {1'b0, data[6]} + {1'b0, data[7]};
    half0 = {1'b0, pair0} + {1'b0, pair1};
    half1 = {1'b0, pair2} + {1'b0, pair3};
    result = {1'b0, half0} + {1'b0, half1};
  end
endmodule

module bitfold(input logic [7:0] data, output logic [3:0] result);
  always_comb result = data[0] + data[1] + data[2] + data[3]
                         + data[4] + data[5] + data[6] + data[7];
endmodule

module bitfold(input logic [7:0] data, output logic [3:0] result);
  always_comb begin
    result = {1'b0, data[0]} + {1'b0, data[1]} + {1'b0, data[2]} + {1'b0, data[3]}
           + {1'b0, data[4]} + {1'b0, data[5]} + {1'b0, data[6]} + {1'b0, data[7]};
  end
endmodule

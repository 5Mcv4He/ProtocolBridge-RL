module bitfold(input logic [7:0] data, output logic [3:0] result);
  logic [1:0] s0, s1, s2, s3;

  always_comb begin
    s0 = {1'b0, data[0]} + {1'b0, data[1]};
    s1 = {1'b0, data[2]} + {1'b0, data[3]};
    s2 = {1'b0, data[4]} + {1'b0, data[5]};
    s3 = {1'b0, data[6]} + {1'b0, data[7]};
    result = ({2'b00, s0} + {2'b00, s1}) + ({2'b00, s2} + {2'b00, s3});
  end
endmodule

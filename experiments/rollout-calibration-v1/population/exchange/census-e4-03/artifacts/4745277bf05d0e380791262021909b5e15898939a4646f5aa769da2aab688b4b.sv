module bitfold(input logic [7:0] data, output logic [3:0] result);
    always_comb begin
        result = {3'b000, data[0]} + {3'b000, data[1]} +
                 {3'b000, data[2]} + {3'b000, data[3]} +
                 {3'b000, data[4]} + {3'b000, data[5]} +
                 {3'b000, data[6]} + {3'b000, data[7]};
    end
endmodule

module bitfold(input logic [7:0] data, output logic [3:0] result);
    always_comb begin
        if (data[0])       result = 4'd0;
        else if (data[1])  result = 4'd1;
        else if (data[2])  result = 4'd2;
        else if (data[3])  result = 4'd3;
        else if (data[4])  result = 4'd4;
        else if (data[5])  result = 4'd5;
        else if (data[6])  result = 4'd6;
        else if (data[7])  result = 4'd7;
        else               result = 4'd8;
    end
endmodule

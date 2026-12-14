module bitfold (
  input  logic [7:0] data,
  output logic [3:0] result
);

  always_comb begin
    casez (data)
      8'b????_???1: result = 4'd0;
      8'b????_??10: result = 4'd1;
      8'b????_?100: result = 4'd2;
      8'b????_1000: result = 4'd3;
      8'b???1_0000: result = 4'd4;
      8'b??10_0000: result = 4'd5;
      8'b?100_0000: result = 4'd6;
      8'b1000_0000: result = 4'd7;
      default:      result = 4'd8;
    endcase
  end

endmodule

module status_register(
    input  logic       clk,
    input  logic       rst_n,
    input  logic       sw_write,
    input  logic [7:0] hw_set,
    input  logic [7:0] sw_data,
    output logic [7:0] status
);

    always_ff @(posedge clk) begin
        if (!rst_n)
            status <= 8'b0;
        else
            status <= (status & ~(sw_write ? sw_data : 8'b0)) | hw_set;
    end

endmodule

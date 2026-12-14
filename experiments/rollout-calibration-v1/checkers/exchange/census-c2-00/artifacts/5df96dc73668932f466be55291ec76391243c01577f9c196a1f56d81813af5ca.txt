module register_checker (
    input  logic       clk,
    input  logic       rst_n,
    input  logic       event_valid,
    input  logic       is_write,
    input  logic [3:0] address,
    input  logic [7:0] write_data,
    input  logic [7:0] read_data,
    output logic       error
);

    logic [7:0] predicted [0:15];
    integer i;

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            error <= 1'b0;
            for (i = 0; i < 16; i = i + 1) begin
                predicted[i] <= 8'hFF;
            end
        end else if (event_valid) begin
            if (is_write) begin
                predicted[address] <= predicted[address] & ~write_data;
            end else if (read_data != predicted[address]) begin
                error <= 1'b1;
            end
        end
    end

endmodule

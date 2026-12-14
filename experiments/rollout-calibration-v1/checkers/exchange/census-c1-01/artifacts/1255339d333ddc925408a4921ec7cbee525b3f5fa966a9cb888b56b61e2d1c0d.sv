module register_checker(
    input  logic       clk,
    input  logic       rst_n,
    input  logic       event_valid,
    input  logic       is_write,
    input  logic [3:0] address,
    input  logic [7:0] write_data,
    input  logic [7:0] read_data,
    output logic       error
);

    logic [7:0] reg_state [0:15];
    integer i;

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            for (i = 0; i < 16; i = i + 1)
                reg_state[i] <= 8'hFF;
            error <= 1'b0;
        end else if (event_valid) begin
            if (is_write) begin
                reg_state[address] <= reg_state[address] & ~write_data;
            end else if (read_data != reg_state[address]) begin
                error <= 1'b1;
            end
        end
    end

endmodule

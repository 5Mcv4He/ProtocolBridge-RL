module register_checker(input logic clk,rst_n,event_valid,is_write,
 input logic [3:0] address,input logic [7:0] write_data,read_data,
 output logic error);
logic [7:0] regs [0:15];
integer idx;

always_ff @(posedge clk) begin
    if (!rst_n) begin
        for (idx = 0; idx <= 15; idx = idx + 1)
            regs[idx] <= 8'hff;
        error <= 1'b0;
    end else begin
        if (event_valid) begin
            if (is_write)
                regs[address] <= regs[address] & ~write_data;
            else if (!error && (read_data != regs[address]))
                error <= 1'b1;
        end
    end
end

endmodule

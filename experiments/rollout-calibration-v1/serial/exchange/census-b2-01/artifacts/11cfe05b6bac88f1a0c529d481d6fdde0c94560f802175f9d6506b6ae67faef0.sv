module swd_read(
    input  wire        clk,
    input  wire        rst_n,
    input  wire        swclk,
    input  wire        swdio,
    input  wire [31:0] read_value,
    output wire        dout,
    output wire        oe
);

    reg        swclk_d;
    reg [3:0]  req_count;
    reg [5:0]  tx_count;
    reg [5:0]  transaction_phase;
    reg [31:0] captured_data;
    reg        parity;
    reg        drive_enable;
    reg        drive_value;

    wire swclk_rise = swclk & ~swclk_d;

    always @(posedge clk) begin
        if (!rst_n) begin
            swclk_d           <= 1'b0;
            req_count         <= 4'd0;
            tx_count          <= 6'd0;
            transaction_phase <= 6'd0;
            captured_data     <= 32'd0;
            parity            <= 1'b0;
            drive_enable      <= 1'b0;
            drive_value       <= 1'b0;
        end else begin
            swclk_d <= swclk;

            if (swclk_rise) begin
                if (drive_enable) begin
                    if (tx_count < 6'd32) begin
                        drive_enable <= 1'b1;
                        drive_value  <= captured_data[tx_count];
                        tx_count     <= tx_count + 6'd1;
                    end else if (tx_count == 6'd32) begin
                        drive_enable <= 1'b1;
                        drive_value  <= parity;
                        tx_count     <= 6'd33;
                    end else begin
                        drive_enable      <= 1'b0;
                        drive_value       <= 1'b0;
                        tx_count          <= 6'd0;
                        req_count         <= 4'd0;
                        transaction_phase <= 6'd0;
                    end
                end else if (transaction_phase == 6'd4) begin
                    drive_enable      <= 1'b0;
                    drive_value       <= 1'b0;
                    tx_count          <= 6'd0;
                    req_count         <= 4'd0;
                    transaction_phase <= 6'd0;
                end else if (transaction_phase != 6'd0) begin
                    transaction_phase <= transaction_phase + 6'd1;
                    drive_enable      <= 1'b0;
                    drive_value       <= 1'b0;
                    tx_count          <= 6'd0;
                end else begin
                    drive_enable <= 1'b0;
                    drive_value  <= 1'b0;
                    tx_count     <= 6'd0;

                    if ((req_count == 4'd0 && !swdio) ||
                        (req_count == 4'd1 && !swdio) ||
                        (req_count == 4'd2 &&  swdio) ||
                        (req_count == 4'd3 && !swdio) ||
                        (req_count == 4'd4 && !swdio) ||
                        (req_count == 4'd5 &&  swdio) ||
                        (req_count == 4'd6 && !swdio)) begin
                        req_count <= req_count + 4'd1;
                    end else if ((req_count == 4'd7) && swdio) begin
                        req_count         <= 4'd0;
                        captured_data     <= read_value;
                        parity            <= ^read_value;
                        transaction_phase <= 6'd1;
                    end else begin
                        req_count         <= 4'd0;
                        transaction_phase <= 6'd0;
                    end
                end
            end
        end
    end

    assign dout = drive_value;
    assign oe   = drive_enable;

endmodule

module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
logic [31:0] reg_c0;
logic [31:0] reg_c4;
logic [31:0] reg_cc;
logic [31:0] reg_10c;
logic wait_active;
logic access_ready;
logic [31:0] enabled_mask;
logic [31:0] write_value;

always_comb begin
    access_ready = psel && penable && wait_active;
    pready = access_ready;

    prdata = 32'b0;
    pslverr = 32'b0;
    enabled_mask = 32'b0;
    write_value = 32'b0;

    if (access_ready) begin
        case (paddr)
            32'h000000c0: begin
                prdata = reg_c0;
                enabled_mask = {{8{pstrb[3]}}, {8{pstrb[2]}},
                                {8{pstrb[1]}}, {8{pstrb[0]}}} &
                               32'hffffffff;
                write_value = (reg_c0 & ~enabled_mask) |
                              (pwdata & enabled_mask);
            end
            32'h000000c4: begin
                prdata = reg_c4;
                enabled_mask = {{8{pstrb[3]}}, {8{pstrb[2]}},
                                {8{pstrb[1]}}, {8{pstrb[0]}}} &
                               32'hf00ff00f;
                write_value = (reg_c4 & ~enabled_mask) |
                              (pwdata & enabled_mask);
            end
            32'h000000cc: begin
                prdata = reg_cc;
                enabled_mask = {{8{pstrb[3]}}, {8{pstrb[2]}},
                                {8{pstrb[1]}}, {8{pstrb[0]}}} &
                               32'h55aa55aa;
                write_value = reg_cc & ~(pwdata & enabled_mask);
            end
            32'h0000010c: begin
                prdata = reg_10c;
            end
            default: begin
                prdata = 32'h00000000;
                pslverr = 1'b1;
            end
        endcase
    end
end

always_ff @(posedge clk) begin
    if (!rst_n) begin
        reg_c0 <= 32'h13572468;
        reg_c4 <= 32'h24681357;
        reg_cc <= 32'hffffffff;
        reg_10c <= 32'h89764523;
        wait_active <= 1'b0;
    end else begin
        if (!psel) begin
            wait_active <= 1'b0;
        end else if (penable) begin
            if (!wait_active) begin
                wait_active <= 1'b1;
            end else begin
                wait_active <= 1'b0;
                if (pwrite) begin
                    case (paddr)
                        32'h000000c0: reg_c0 <= write_value;
                        32'h000000c4: reg_c4 <= write_value;
                        32'h000000cc: reg_cc <= write_value;
                        default: begin
                        end
                    endcase
                end
            end
        end else begin
            wait_active <= 1'b0;
        end
    end
end

endmodule

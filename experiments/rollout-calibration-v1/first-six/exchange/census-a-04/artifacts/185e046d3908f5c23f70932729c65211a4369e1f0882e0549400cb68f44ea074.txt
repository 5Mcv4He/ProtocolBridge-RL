module bridge(
    input logic clk, rst_n, psel, penable, pwrite,
    input logic [31:0] paddr, pwdata,
    input logic [3:0] pstrb,
    output logic [31:0] prdata,
    output logic pready, pslverr
);

    logic [31:0] rw_reg;
    logic [31:0] w1c_reg;

    assign pready = rst_n && psel && penable;

    always_comb begin
        prdata  = 32'b0;
        pslverr = 1'b0;

        if (!rst_n) begin
            prdata  = 32'b0;
            pslverr = 1'b0;
        end else if (psel && penable) begin
            case (paddr)
                32'h00000040: prdata = rw_reg;
                32'h00000054: prdata = w1c_reg;
                default: begin
                    prdata  = 32'b0;
                    pslverr = 1'b1;
                end
            endcase
        end
    end

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            rw_reg  <= 32'h89abcdef;
            w1c_reg <= 32'hfedcba98;
        end else if (psel && penable) begin
            if (pwrite) begin
                case (paddr)
                    32'h00000040: begin
                        if (pstrb[0]) rw_reg[7:0]   <= (rw_reg[7:0]   & ~8'h81) |
                                                     (pwdata[7:0]   &  8'h81);
                        if (pstrb[1]) rw_reg[15:8]  <= rw_reg[15:8]  & ~8'h00;
                        if (pstrb[2]) rw_reg[23:16] <= rw_reg[23:16] & ~8'h00;
                        if (pstrb[3]) rw_reg[31:24] <= (rw_reg[31:24] & ~8'h81) |
                                                     (pwdata[31:24] &  8'h81);
                    end
                    32'h00000054: begin
                        if (pstrb[0]) w1c_reg[7:0]   <= w1c_reg[7:0]   & ~(pwdata[7:0]   & 8'h0f);
                        if (pstrb[1]) w1c_reg[15:8]  <= w1c_reg[15:8]  & ~(pwdata[15:8]  & 8'h0f);
                        if (pstrb[2]) w1c_reg[23:16] <= w1c_reg[23:16] & ~(pwdata[23:16] & 8'h0f);
                        if (pstrb[3]) w1c_reg[31:24] <= w1c_reg[31:24] & ~(pwdata[31:24] & 8'h0f);
                    end
                    default: begin
                        rw_reg  <= rw_reg;
                        w1c_reg <= w1c_reg;
                    end
                endcase
            end
        end
    end

endmodule

module bridge(
 input logic clk,
 input logic rst_n,
 input logic psel,
 input logic penable,
 input logic pwrite,
 input logic [31:0] paddr,
 input logic [31:0] pwdata,
 input logic [3:0] pstrb,
 output logic [31:0] prdata,
 output logic pready,
 output logic pslverr
);

    logic [31:0] reg_special;
    logic [31:0] reg_w1c;
    logic [31:0] reg_ro;
    logic [1:0]  wait_count;
    logic        wait_active;

    wire [31:0] byte_mask;
    assign byte_mask = {{8{pstrb[3]}}, {8{pstrb[2]}}, {8{pstrb[1]}}, {8{pstrb[0]}}};

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            reg_special <= 32'ha5a55a5a;
            reg_w1c     <= 32'hffffffff;
            reg_ro      <= 32'h12345678;
            wait_count  <= 2'd0;
            wait_active <= 1'b0;
        end else begin
            if (psel && penable) begin
                if (wait_count == 2'd2) begin
                    wait_count  <= 2'd0;
                    wait_active <= 1'b0;
                    if (pwrite) begin
                        if (paddr == 32'hffffffe0) begin
                            reg_special <= (reg_special & ~(32'ha50000a5 & byte_mask)) |
                                           (pwdata & 32'ha50000a5 & byte_mask);
                        end else if (paddr == 32'hffffffe8) begin
                            reg_w1c <= reg_w1c & ~(pwdata & 32'h01010101 & byte_mask);
                        end
                    end
                end else begin
                    wait_count  <= wait_count + 2'd1;
                    wait_active <= 1'b1;
                end
            end else begin
                wait_count  <= 2'd0;
                wait_active <= 1'b0;
            end
        end
    end

    always_comb begin
        pready  = 1'b0;
        pslverr = 1'b0;
        prdata  = 32'h0;
        if (rst_n && psel && penable && (wait_count == 2'd2)) begin
            pready = 1'b1;
            case (paddr)
                32'hffffffe0: begin
                    pslverr = 1'b0;
                    prdata  = reg_special;
                end
                32'hffffffe8: begin
                    pslverr = 1'b0;
                    prdata  = reg_w1c;
                end
                32'hffffffec: begin
                    pslverr = 1'b0;
                    prdata  = reg_ro;
                end
                default: begin
                    pslverr = 1'b1;
                    prdata  = 32'h0;
                end
            endcase
        end
    end

endmodule

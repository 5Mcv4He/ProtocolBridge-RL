module bridge(
    input  logic        clk,
    input  logic        rst_n,
    input  logic        psel,
    input  logic        penable,
    input  logic        pwrite,
    input  logic [31:0] paddr,
    input  logic [31:0] pwdata,
    input  logic [3:0]  pstrb,
    output logic [31:0] prdata,
    output logic        pready,
    output logic        pslverr
);
    logic [31:0] rw_word;
    logic [31:0] w1c_word;
    logic [1:0]  wait_count;

    wire [31:0] rw_write_mask  = 32'h81000081;
    wire [31:0] w1c_write_mask = 32'h0f0f0f0f;
    wire [31:0] rw_strb_mask   = {{8{pstrb[3]}}, {8{pstrb[2]}},
                                  {8{pstrb[1]}}, {8{pstrb[0]}}};
    wire [31:0] rw_enabled     = rw_write_mask & rw_strb_mask;
    wire [31:0] w1c_enabled    = w1c_write_mask & rw_strb_mask;

    wire rw_access  = (paddr == 32'h00000040);
    wire w1c_access = (paddr == 32'h00000054);
    wire mapped     = rw_access | w1c_access;

    always_comb begin
        prdata  = 32'h00000000;
        pready  = 1'b0;
        pslverr = 1'b0;

        if (rst_n && psel && penable && (wait_count == 2'd3)) begin
            pready  = 1'b1;
            pslverr = !mapped;
            if (!pwrite) begin
                if (rw_access) begin
                    prdata = rw_word;
                end else if (w1c_access) begin
                    prdata = w1c_word;
                end
            end
        end
    end

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            rw_word    <= 32'h89abcdef;
            w1c_word   <= 32'hfedcba98;
            wait_count <= 2'd0;
        end else begin
            if (psel && penable) begin
                if (pready) begin
                    wait_count <= 2'd0;
                    if (pwrite && rw_access) begin
                        rw_word <= (rw_word & ~rw_enabled) |
                                   (pwdata & rw_enabled);
                    end
                    if (pwrite && w1c_access) begin
                        w1c_word <= w1c_word & ~(pwdata & w1c_enabled);
                    end
                end else begin
                    wait_count <= wait_count + 2'd1;
                end
            end else begin
                wait_count <= 2'd0;
            end
        end
    end
endmodule

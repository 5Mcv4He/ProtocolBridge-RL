module rffe_register(
    input  logic clk,
    input  logic rst_n,
    input  logic sclk,
    input  logic sdata,
    output logic sdata_out,
    output logic sdata_oe
);

    localparam logic [2:0] ST_IDLE       = 3'd0;
    localparam logic [2:0] ST_CMD        = 3'd1;
    localparam logic [2:0] ST_CMD_PAR    = 3'd2;
    localparam logic [2:0] ST_WRITE_DATA = 3'd3;
    localparam logic [2:0] ST_WRITE_PAR  = 3'd4;
    localparam logic [2:0] ST_READ_PARK  = 3'd5;
    localparam logic [2:0] ST_READ_DATA  = 3'd6;
    localparam logic [2:0] ST_READ_PAR   = 3'd7;

    logic [2:0]   state;
    logic [127:0] regs;
    logic [3:0]   addr;
    logic [6:0]   shift;
    logic [3:0]   bit_count;
    logic [7:0]   rd_shift;
    logic         sclk_d;
    logic         oe_r;
    logic         out_r;
    logic         release_pending;
    logic [17:0]  release_count;

    assign sdata_oe  = oe_r;
    assign sdata_out = out_r;

    function automatic logic [127:0] clear_byte(
        input logic [127:0] old_regs,
        input logic [3:0]   byte_addr,
        input logic [7:0]   write_mask
    );
        integer i;
        begin
            clear_byte = old_regs;
            for (i = 0; i < 8; i = i + 1)
                clear_byte[(byte_addr * 8) + i] =
                    old_regs[(byte_addr * 8) + i] & ~write_mask[i];
        end
    endfunction

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state           <= ST_IDLE;
            regs            <= {128{1'b1}};
            addr            <= 4'd0;
            shift           <= 7'd0;
            bit_count       <= 4'd0;
            rd_shift        <= 8'd0;
            sclk_d          <= 1'b0;
            oe_r            <= 1'b0;
            out_r           <= 1'b0;
            release_pending <= 1'b0;
            release_count   <= 18'd0;
        end else begin
            sclk_d <= sclk;

            if (release_pending) begin
                if (release_count == 18'd0) begin
                    oe_r            <= 1'b0;
                    out_r           <= 1'b0;
                    release_pending <= 1'b0;
                end else begin
                    release_count <= release_count - 18'd1;
                end
            end

            case (state)
                ST_IDLE: begin
                    if (~sclk & sclk_d && sdata) begin
                        state     <= ST_CMD;
                        bit_count <= 4'd0;
                        shift     <= 7'd0;
                    end
                end

                ST_CMD: begin
                    if (sclk & ~sclk_d) begin
                        shift <= {shift[5:0], sdata};
                        if (bit_count == 4'd6)
                            state <= ST_CMD_PAR;
                        else
                            bit_count <= bit_count + 4'd1;
                    end
                end

                ST_CMD_PAR: begin
                    if (sclk & ~sclk_d) begin
                        addr <= shift[3:0];
                        if (shift[6]) begin
                            state     <= ST_READ_PARK;
                            rd_shift  <= regs[shift[3:0] * 8 +: 8];
                            bit_count <= 4'd0;
                        end else begin
                            state     <= ST_WRITE_DATA;
                            bit_count <= 4'd0;
                        end
                    end
                end

                ST_WRITE_DATA: begin
                    if (sclk & ~sclk_d) begin
                        shift <= {shift[6:0], sdata};
                        if (bit_count == 4'd7)
                            state <= ST_WRITE_PAR;
                        else
                            bit_count <= bit_count + 4'd1;
                    end
                end

                ST_WRITE_PAR: begin
                    if (sclk & ~sclk_d) begin
                        regs  <= clear_byte(regs, addr, shift[7:0]);
                        state <= ST_IDLE;
                    end
                end

                ST_READ_PARK: begin
                    if (sclk & ~sclk_d) begin
                        oe_r      <= 1'b1;
                        out_r     <= rd_shift[7];
                        rd_shift  <= {rd_shift[6:0], 1'b0};
                        bit_count <= 4'd1;
                        state     <= ST_READ_DATA;
                    end
                end

                ST_READ_DATA: begin
                    if (~sclk & sclk_d) begin
                        if (bit_count <= 4'd7) begin
                            out_r     <= rd_shift[7];
                            rd_shift  <= {rd_shift[6:0], 1'b0};
                            bit_count <= bit_count + 4'd1;
                        end else begin
                            out_r <= ~(^rd_shift);
                            state <= ST_READ_PAR;
                        end
                    end
                end

                ST_READ_PAR: begin
                    if (~sclk & sclk_d) begin
                        out_r           <= 1'b0;
                        release_pending <= 1'b1;
                        release_count   <= 18'd5;
                        state           <= ST_IDLE;
                    end
                end

                default: state <= ST_IDLE;
            endcase
        end
    end

endmodule

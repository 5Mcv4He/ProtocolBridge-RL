module i2c_sink (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        scl,
    input  logic        sda,
    output logic        sda_drive_low,
    output logic        item_valid,
    output logic [15:0] item_data
);

    /* All state changes are subordinate to sampled bus history.  Stage 0
       and stage 1 provide a conventional two-stage synchronizer; the extra
       edge history makes START and STOP recognition local to one sample. */
    logic [3:0] scl_hist;
    logic [2:0] sda_hist;

    logic        in_frame;
    logic        receiving_bits;
    logic [2:0]  bit_count;
    logic [7:0]  byte_shift;
    logic        have_first_byte;
    logic [15:0] word_shift;

    logic        ack_active;
    logic        ack_high_seen;
    logic [4:0]  ack_release_count;

    wire scl_now  = scl_hist[1];
    wire sda_now  = sda_hist[1];
    wire scl_rise = (scl_hist[2:1] == 2'b01);
    wire scl_fall = (scl_hist[2:1] == 2'b10);

    wire start_cond = !in_frame && scl_now && scl_hist[2] &&
                      scl_hist[0] && sda_hist[1] && !sda_now;
    wire stop_cond  = in_frame && scl_now && scl_hist[2] &&
                      scl_hist[0] && !sda_hist[1] && sda_now;

    wire [7:0] sample_byte = {byte_shift[6:0], sda_now};

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            scl_hist          <= 4'b1111;
            sda_hist          <= 3'b111;
            in_frame          <= 1'b0;
            receiving_bits    <= 1'b0;
            bit_count         <= 3'd0;
            byte_shift        <= 8'd0;
            have_first_byte   <= 1'b0;
            word_shift        <= 16'd0;
            ack_active        <= 1'b0;
            ack_high_seen     <= 1'b0;
            ack_release_count <= 5'd0;
            sda_drive_low     <= 1'b0;
            item_valid        <= 1'b0;
            item_data         <= 16'd0;
        end else begin
            scl_hist   <= {scl_hist[2:0], scl};
            sda_hist   <= {sda_hist[1:0], sda};
            item_valid <= 1'b0;

            /* ACK is established/released 300 ns after the corresponding
               pin fall.  The sampled fall is two clocks after that pin
               edge, and a three-clock local delay gives the lower bound of
               the specified 300--1000 ns window. */
            if (ack_active && !ack_high_seen &&
                (ack_release_count != 5'd0)) begin
                ack_release_count <= ack_release_count - 1'b1;
                if (ack_release_count == 5'd1) begin
                    sda_drive_low     <= 1'b1;
                    ack_release_count <= 5'd0;
                end
            end
            if (ack_active && ack_high_seen &&
                (ack_release_count != 5'd0)) begin
                ack_release_count <= ack_release_count - 1'b1;
                if (ack_release_count == 5'd1) begin
                    ack_active        <= 1'b0;
                    ack_high_seen     <= 1'b0;
                    sda_drive_low     <= 1'b0;
                    ack_release_count <= 5'd0;
                end
            end

            if (start_cond) begin
                in_frame          <= 1'b1;
                receiving_bits    <= 1'b0;
                bit_count         <= 3'd0;
                have_first_byte   <= 1'b0;
                ack_active        <= 1'b0;
                ack_high_seen     <= 1'b0;
                ack_release_count <= 5'd0;
                sda_drive_low     <= 1'b0;
            end else if (stop_cond) begin
                in_frame          <= 1'b0;
                receiving_bits    <= 1'b0;
                bit_count         <= 3'd0;
                have_first_byte   <= 1'b0;
                ack_active        <= 1'b0;
                ack_high_seen     <= 1'b0;
                ack_release_count <= 5'd0;
                sda_drive_low     <= 1'b0;
            end else if (in_frame && scl_rise) begin
                if (receiving_bits) begin
                    byte_shift <= sample_byte;
                    if (bit_count == 3'd7) begin
                        bit_count      <= 3'd0;
                        receiving_bits <= 1'b0;
                        ack_active     <= 1'b1;
                        ack_high_seen  <= 1'b0;
                        if (have_first_byte) begin
                            item_data      <= {word_shift[7:0], sample_byte};
                            item_valid     <= 1'b1;
                            have_first_byte <= 1'b0;
                        end else begin
                            word_shift      <= {word_shift[7:0], sample_byte};
                            have_first_byte <= 1'b1;
                        end
                    end else begin
                        bit_count <= bit_count + 1'b1;
                    end
                end else if (ack_active && !ack_high_seen) begin
                    ack_high_seen <= 1'b1;
                end
            end else if (in_frame && scl_fall) begin
                if (ack_active && !ack_high_seen) begin
                    sda_drive_low     <= 1'b1;
                end else if (ack_active && ack_high_seen) begin
                    ack_release_count <= 5'd28;
                end else if (!receiving_bits) begin
                    receiving_bits <= 1'b1;
                    bit_count      <= 3'd0;
                end
            end
        end
    end
endmodule

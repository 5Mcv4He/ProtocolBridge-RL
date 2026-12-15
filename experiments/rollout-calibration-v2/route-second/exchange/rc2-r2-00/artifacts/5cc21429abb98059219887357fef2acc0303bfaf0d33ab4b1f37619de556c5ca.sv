module bridge(
 input logic clk,rst_n,
 input logic [31:0] s_awaddr, input logic s_awvalid, output logic s_awready,
 input logic [31:0] s_wdata, input logic [3:0] s_wstrb, input logic s_wvalid, output logic s_wready,
 output logic [1:0] s_bresp, output logic s_bvalid, input logic s_bready,
 input logic [31:0] s_araddr, input logic s_arvalid, output logic s_arready,
 output logic [31:0] s_rdata, output logic [1:0] s_rresp, output logic s_rvalid, input logic s_rready,
 output logic [31:0] paddr,pwdata, output logic [3:0] pstrb, output logic [2:0] pprot,
 output logic [2:0] psel, output logic penable,pwrite, input logic [95:0] prdata, input logic [2:0] pready,pslverr
);
  localparam logic [2:0] ST_IDLE  = 3'd0;
  localparam logic [2:0] ST_SETUP = 3'd1;
  localparam logic [2:0] ST_WAIT  = 3'd2;
  localparam logic [2:0] ST_WRESP = 3'd3;
  localparam logic [2:0] ST_RRESP = 3'd4;

  logic [2:0] state;
  logic [2:0] req_valid;
  logic [2:0] sel;
  logic aw_pending, w_pending;
  logic [31:0] awaddr_r, wdata_r;
  logic [3:0] wstrb_r;
  logic [31:0] paddr_r, pwdata_r;
  logic [3:0] pstrb_r;
  logic [1:0] bresp_r, rresp_r;
  logic [31:0] rdata_r;
  logic pwrite_r;

  logic aw_fire, w_fire, ar_fire;
  logic aw_dec, ar_dec;
  logic [2:0] aw_sel, ar_sel;
  logic [31:0] aw_offset, ar_offset;
  logic apb_done;
  logic selected_pready;
  logic [31:0] selected_rdata;
  logic selected_error;
  logic both_w_halves;
  logic new_aw_dec;
  logic [2:0] new_aw_sel;
  logic [31:0] new_aw_offset;

  always_comb begin
    aw_dec = 1'b0;
    aw_sel = 3'b000;
    aw_offset = awaddr_r;
    if ((awaddr_r >= 32'h00020004) && (awaddr_r <= 32'h00021007)) begin
      aw_dec = 1'b1;
      aw_sel = 3'b001;
      aw_offset = awaddr_r - 32'h00020004;
    end else if ((awaddr_r >= 32'h0002100c) && (awaddr_r <= 32'h0002101b)) begin
      aw_dec = 1'b1;
      aw_sel = 3'b010;
      aw_offset = awaddr_r - 32'h0002100c;
    end else if ((awaddr_r >= 32'h00001004) && (awaddr_r <= 32'h00001043)) begin
      aw_dec = 1'b1;
      aw_sel = 3'b100;
      aw_offset = awaddr_r - 32'h00001004;
    end

    new_aw_dec = 1'b0;
    new_aw_sel = 3'b000;
    new_aw_offset = s_awaddr;
    if ((s_awaddr >= 32'h00020004) && (s_awaddr <= 32'h00021007)) begin
      new_aw_dec = 1'b1;
      new_aw_sel = 3'b001;
      new_aw_offset = s_awaddr - 32'h00020004;
    end else if ((s_awaddr >= 32'h0002100c) && (s_awaddr <= 32'h0002101b)) begin
      new_aw_dec = 1'b1;
      new_aw_sel = 3'b010;
      new_aw_offset = s_awaddr - 32'h0002100c;
    end else if ((s_awaddr >= 32'h00001004) && (s_awaddr <= 32'h00001043)) begin
      new_aw_dec = 1'b1;
      new_aw_sel = 3'b100;
      new_aw_offset = s_awaddr - 32'h00001004;
    end

    ar_dec = 1'b0;
    ar_sel = 3'b000;
    ar_offset = s_araddr;
    if ((s_araddr >= 32'h00020004) && (s_araddr <= 32'h00021007)) begin
      ar_dec = 1'b1;
      ar_sel = 3'b001;
      ar_offset = s_araddr - 32'h00020004;
    end else if ((s_araddr >= 32'h0002100c) && (s_araddr <= 32'h0002101b)) begin
      ar_dec = 1'b1;
      ar_sel = 3'b010;
      ar_offset = s_araddr - 32'h0002100c;
    end else if ((s_araddr >= 32'h00001004) && (s_araddr <= 32'h00001043)) begin
      ar_dec = 1'b1;
      ar_sel = 3'b100;
      ar_offset = s_araddr - 32'h00001004;
    end

    s_awready = (state == ST_IDLE) && !req_valid[0];
    s_wready  = (state == ST_IDLE) && !req_valid[1];
    s_arready = (state == ST_IDLE) && (req_valid == 3'b000) &&
                !(s_awvalid || s_wvalid);

    aw_fire = s_awvalid && s_awready;
    w_fire  = s_wvalid && s_wready;
    ar_fire = s_arvalid && s_arready;

    both_w_halves = (aw_fire || aw_pending) && (w_fire || w_pending);

    psel = 3'b000;
    penable = 1'b0;
    if (state == ST_SETUP || state == ST_WAIT) begin
      psel = sel;
      penable = (state == ST_WAIT);
    end

    paddr = paddr_r;
    pwdata = pwdata_r;
    pstrb = pstrb_r;
    pwrite = pwrite_r;
    pprot = 3'b000;

    selected_pready = 1'b0;
    selected_rdata = 32'd0;
    selected_error = 1'b0;
    case (sel)
      3'b001: begin
        selected_pready = pready[0];
        selected_rdata = prdata[31:0];
        selected_error = pslverr[0];
      end
      3'b010: begin
        selected_pready = pready[1];
        selected_rdata = prdata[63:32];
        selected_error = pslverr[1];
      end
      3'b100: begin
        selected_pready = pready[2];
        selected_rdata = prdata[95:64];
        selected_error = pslverr[2];
      end
      default: begin
        selected_pready = 1'b0;
        selected_rdata = 32'd0;
        selected_error = 1'b0;
      end
    endcase

    apb_done = (state == ST_WAIT) && selected_pready;

    s_bresp = bresp_r;
    s_bvalid = (state == ST_WRESP);
    s_rdata = rdata_r;
    s_rresp = rresp_r;
    s_rvalid = (state == ST_RRESP);
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      state <= ST_IDLE;
      req_valid <= 3'b000;
      sel <= 3'b000;
      aw_pending <= 1'b0;
      w_pending <= 1'b0;
      awaddr_r <= 32'd0;
      wdata_r <= 32'd0;
      wstrb_r <= 4'd0;
      paddr_r <= 32'd0;
      pwdata_r <= 32'd0;
      pstrb_r <= 4'd0;
      pwrite_r <= 1'b0;
      bresp_r <= 2'b00;
      rresp_r <= 2'b00;
      rdata_r <= 32'd0;
    end else begin
      case (state)
        ST_IDLE: begin
          if (ar_fire) begin
            req_valid <= 3'b100;
            pwrite_r <= 1'b0;
            if (ar_dec) begin
              sel <= ar_sel;
              paddr_r <= ar_offset;
              pwdata_r <= 32'd0;
              pstrb_r <= 4'd0;
              state <= ST_SETUP;
            end else begin
              sel <= 3'b000;
              paddr_r <= 32'd0;
              pwdata_r <= 32'd0;
              pstrb_r <= 4'd0;
              rdata_r <= 32'd0;
              rresp_r <= 2'b11;
              state <= ST_RRESP;
            end
          end else begin
            if (aw_fire) begin
              aw_pending <= 1'b1;
              req_valid[0] <= 1'b1;
              awaddr_r <= s_awaddr;
            end
            if (w_fire) begin
              w_pending <= 1'b1;
              req_valid[1] <= 1'b1;
              wdata_r <= s_wdata;
              wstrb_r <= s_wstrb;
            end

            if (both_w_halves) begin
              req_valid <= 3'b011;
              aw_pending <= 1'b0;
              w_pending <= 1'b0;
              pwrite_r <= 1'b1;
              if (aw_fire ? new_aw_dec : aw_dec) begin
                sel <= aw_fire ? new_aw_sel : aw_sel;
                paddr_r <= aw_fire ? new_aw_offset : aw_offset;
                pwdata_r <= w_fire ? s_wdata : wdata_r;
                pstrb_r <= w_fire ? s_wstrb : wstrb_r;
                state <= ST_SETUP;
              end else begin
                sel <= 3'b000;
                paddr_r <= 32'd0;
                pwdata_r <= 32'd0;
                pstrb_r <= 4'd0;
                bresp_r <= 2'b11;
                state <= ST_WRESP;
              end
            end
          end
        end

        ST_SETUP: begin
          state <= ST_WAIT;
        end

        ST_WAIT: begin
          if (apb_done) begin
            if (req_valid[2]) begin
              rdata_r <= selected_rdata;
              rresp_r <= selected_error ? 2'b10 : 2'b00;
              state <= ST_RRESP;
            end else begin
              bresp_r <= selected_error ? 2'b10 : 2'b00;
              state <= ST_WRESP;
            end
          end
        end

        ST_WRESP: begin
          if (s_bready) begin
            req_valid <= 3'b000;
            aw_pending <= 1'b0;
            w_pending <= 1'b0;
            sel <= 3'b000;
            state <= ST_IDLE;
          end
        end

        ST_RRESP: begin
          if (s_rready) begin
            req_valid <= 3'b000;
            sel <= 3'b000;
            state <= ST_IDLE;
          end
        end

        default: begin
          state <= ST_IDLE;
          req_valid <= 3'b000;
          sel <= 3'b000;
        end
      endcase
    end
  end
endmodule

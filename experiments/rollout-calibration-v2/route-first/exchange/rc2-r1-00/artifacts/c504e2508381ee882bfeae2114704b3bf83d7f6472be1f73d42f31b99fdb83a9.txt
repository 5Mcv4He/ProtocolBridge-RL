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

  typedef enum logic [2:0] {
    ST_IDLE,
    ST_WAIT_HALVES,
    ST_APB_SETUP,
    ST_APB_ACCESS,
    ST_RESPONSE
  } state_t;

  state_t state;

  logic aw_have;
  logic [31:0] aw_addr_q;
  logic aw_mapped_q;
  logic [1:0] aw_target_q;
  logic [31:0] aw_local_q;
  logic w_have;
  logic [31:0] w_data_q;
  logic [3:0]  w_strb_q;

  logic is_read_q;
  logic selected_valid_q;
  logic [2:0] selected_q;
  logic [31:0] req_addr_q;
  logic [31:0] write_data_q;
  logic [3:0]  write_strb_q;

  logic [1:0] resp_q;
  logic [31:0] read_data_q;

  logic aw_mapped;
  logic [1:0] aw_target;
  logic [31:0] aw_local;
  logic ar_mapped;
  logic [1:0] ar_target;
  logic [31:0] ar_local;

  always_comb begin
    aw_mapped = 1'b0;
    aw_target = 2'd0;
    aw_local  = 32'd0;
    if ((s_awaddr >= 32'h00001004) && (s_awaddr <= 32'h00002007)) begin
      aw_mapped = 1'b1;
      aw_target = 2'd0;
      aw_local  = s_awaddr - 32'h00001004;
    end else if ((s_awaddr >= 32'h00002008) && (s_awaddr <= 32'h00002017)) begin
      aw_mapped = 1'b1;
      aw_target = 2'd1;
      aw_local  = s_awaddr - 32'h00002008;
    end else if ((s_awaddr >= 32'h00002018) && (s_awaddr <= 32'h00002057)) begin
      aw_mapped = 1'b1;
      aw_target = 2'd2;
      aw_local  = s_awaddr - 32'h00002018;
    end

    ar_mapped = 1'b0;
    ar_target = 2'd0;
    ar_local  = 32'd0;
    if ((s_araddr >= 32'h00001004) && (s_araddr <= 32'h00002007)) begin
      ar_mapped = 1'b1;
      ar_target = 2'd0;
      ar_local  = s_araddr - 32'h00001004;
    end else if ((s_araddr >= 32'h00002008) && (s_araddr <= 32'h00002017)) begin
      ar_mapped = 1'b1;
      ar_target = 2'd1;
      ar_local  = s_araddr - 32'h00002008;
    end else if ((s_araddr >= 32'h00002018) && (s_araddr <= 32'h00002057)) begin
      ar_mapped = 1'b1;
      ar_target = 2'd2;
      ar_local  = s_araddr - 32'h00002018;
    end
  end

  always_comb begin
    s_awready = 1'b0;
    s_wready  = 1'b0;
    s_arready = 1'b0;

    if (rst_n) begin
      if ((state == ST_IDLE) || (state == ST_WAIT_HALVES)) begin
        s_awready = !aw_have;
        s_wready  = !w_have;
      end

      if (state == ST_IDLE) begin
        s_arready = !s_awvalid && !s_wvalid;
      end
    end
  end

  always_comb begin
    paddr  = req_addr_q;
    pwdata = write_data_q;
    pstrb  = is_read_q ? 4'b0000 : write_strb_q;
    pwrite = !is_read_q;
    pprot  = 3'b000;
    psel   = 3'b000;
    penable = 1'b0;

    if (((state == ST_APB_SETUP) || (state == ST_APB_ACCESS)) &&
        selected_valid_q) begin
      psel[selected_q] = 1'b1;
      penable = (state == ST_APB_ACCESS);
    end
  end

  always_comb begin
    s_bvalid = (state == ST_RESPONSE) && !is_read_q;
    s_rvalid = (state == ST_RESPONSE) && is_read_q;
    s_bresp  = resp_q;
    s_rresp  = resp_q;
    s_rdata  = read_data_q;
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      state            <= ST_IDLE;
      aw_have          <= 1'b0;
      aw_addr_q        <= 32'd0;
      aw_mapped_q      <= 1'b0;
      aw_target_q      <= 2'd0;
      aw_local_q       <= 32'd0;
      w_have           <= 1'b0;
      w_data_q         <= 32'd0;
      w_strb_q         <= 4'd0;
      is_read_q        <= 1'b0;
      selected_valid_q <= 1'b0;
      selected_q       <= 2'd0;
      req_addr_q       <= 32'd0;
      write_data_q     <= 32'd0;
      write_strb_q     <= 4'd0;
      resp_q           <= 2'd0;
      read_data_q      <= 32'd0;
    end else begin
      case (state)
        ST_IDLE: begin
          if (s_arready && s_arvalid) begin
            is_read_q        <= 1'b1;
            selected_valid_q <= ar_mapped;
            selected_q       <= ar_target;
            req_addr_q       <= ar_local;
            write_data_q     <= 32'd0;
            write_strb_q     <= 4'd0;
            resp_q           <= 2'd0;
            read_data_q      <= 32'd0;
            if (ar_mapped)
              state <= ST_APB_SETUP;
            else begin
              resp_q <= 2'b11;
              state  <= ST_RESPONSE;
            end
          end else if (s_awready && s_awvalid) begin
            aw_have     <= 1'b1;
            aw_addr_q   <= s_awaddr;
            aw_mapped_q <= aw_mapped;
            aw_target_q <= aw_target;
            aw_local_q  <= aw_local;
            if (s_wready && s_wvalid) begin
              w_have       <= 1'b1;
              w_data_q     <= s_wdata;
              w_strb_q     <= s_wstrb;
              is_read_q    <= 1'b0;
              write_data_q <= s_wdata;
              write_strb_q <= s_wstrb;
              if (aw_mapped) begin
                selected_valid_q <= 1'b1;
                selected_q       <= aw_target;
                req_addr_q       <= aw_local;
                state            <= ST_APB_SETUP;
              end else begin
                selected_valid_q <= 1'b0;
                resp_q           <= 2'b11;
                state            <= ST_RESPONSE;
              end
            end else begin
              state <= ST_WAIT_HALVES;
            end
          end else if (s_wready && s_wvalid) begin
            w_have   <= 1'b1;
            w_data_q <= s_wdata;
            w_strb_q <= s_wstrb;
            state    <= ST_WAIT_HALVES;
          end
        end

        ST_WAIT_HALVES: begin
          if (s_awready && s_awvalid) begin
            aw_have     <= 1'b1;
            aw_addr_q   <= s_awaddr;
            aw_mapped_q <= aw_mapped;
            aw_target_q <= aw_target;
            aw_local_q  <= aw_local;
            if (w_have) begin
              is_read_q    <= 1'b0;
              write_data_q <= w_data_q;
              write_strb_q <= w_strb_q;
              if (aw_mapped) begin
                selected_valid_q <= 1'b1;
                selected_q       <= aw_target;
                req_addr_q       <= aw_local;
                state            <= ST_APB_SETUP;
              end else begin
                selected_valid_q <= 1'b0;
                resp_q           <= 2'b11;
                state            <= ST_RESPONSE;
              end
            end
          end else if (s_wready && s_wvalid) begin
            w_have   <= 1'b1;
            w_data_q <= s_wdata;
            w_strb_q <= s_wstrb;
            if (aw_have) begin
              is_read_q    <= 1'b0;
              write_data_q <= s_wdata;
              write_strb_q <= s_wstrb;
              if (aw_mapped_q) begin
                selected_valid_q <= 1'b1;
                selected_q       <= aw_target_q;
                req_addr_q       <= aw_local_q;
                state            <= ST_APB_SETUP;
              end else begin
                selected_valid_q <= 1'b0;
                resp_q           <= 2'b11;
                state            <= ST_RESPONSE;
              end
            end
          end
        end

        ST_APB_SETUP: begin
          state <= ST_APB_ACCESS;
        end

        ST_APB_ACCESS: begin
          if (selected_valid_q && pready[selected_q]) begin
            resp_q <= pslverr[selected_q] ? 2'b10 : 2'b00;
            if (is_read_q)
              read_data_q <= prdata[32*selected_q +: 32];
            else
              read_data_q <= 32'd0;
            state <= ST_RESPONSE;
          end
        end

        ST_RESPONSE: begin
          if (is_read_q) begin
            if (s_rvalid && s_rready)
              state <= ST_IDLE;
          end else begin
            if (s_bvalid && s_bready)
              state <= ST_IDLE;
          end
        end

        default: state <= ST_IDLE;
      endcase
    end
  end

endmodule

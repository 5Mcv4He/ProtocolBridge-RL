// Finite AHB-Lite to APB4 converter.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

  localparam logic [31:0] BASE  = 32'h80001004;
  localparam logic [31:0] LIMIT = 32'h80011000;

  typedef enum logic [2:0] {
    ST_IDLE, ST_SETUP, ST_ACCESS, ST_ERR1, ST_ERR2, ST_ACC_DONE
  } state_t;

  state_t state;

  // Accepted next AHB request fields
  logic [31:0] t_addr_q, t_wdata_q;
  logic        t_write_q;
  logic [3:0]  t_strb_q;

  logic        pend_valid_q, pend_err_q;
  logic [31:0] pend_addr_q, pend_wdata_q;
  logic        pend_write_q;
  logic [3:0]  pend_strb_q;

  wire req = hsel & htrans[1];

  logic [31:0] off;
  logic        mapped;
  logic [3:0]  dec_strb;
  logic        size_ok;

  always_comb begin
    off     = haddr - BASE;
    mapped  = (haddr >= BASE) && (haddr < LIMIT);
    size_ok = (hsize == 3'd1) || (hsize == 3'd2) || (hsize == 3'd4);
    case (off[1:0])
      2'd0:    dec_strb = 4'b0001;
      2'd1:    dec_strb = 4'b0010;
      2'd2:    dec_strb = 4'b0100;
      default: dec_strb = 4'b1000;
    endcase
  end

  // current transfer's APB address/strobe from stored fields
  logic [31:0] cur_apb_addr;
  logic [3:0]  cur_strb;
  assign cur_apb_addr = {t_addr_q[31:2], 2'b00};
  assign cur_strb     = t_write_q ? t_strb_q : 4'd0;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      state        <= ST_IDLE;
      t_addr_q     <= 32'd0;
      t_wdata_q    <= 32'd0;
      t_write_q    <= 1'b0;
      t_strb_q     <= 4'd0;
      pend_valid_q <= 1'b0;
      pend_err_q   <= 1'b0;
      pend_addr_q  <= 32'd0;
      pend_wdata_q <= 32'd0;
      pend_write_q <= 1'b0;
      pend_strb_q  <= 4'd0;
      hreadyout    <= 1'b1;
      hresp        <= 1'b0;
      hrdata       <= 32'd0;
      psel         <= 1'b0;
      penable      <= 1'b0;
      pwrite       <= 1'b0;
      paddr        <= 32'd0;
      pwdata       <= 32'd0;
      pstrb        <= 4'd0;
      pprot        <= 3'd0;
    end else begin
      psel    <= 1'b0;
      penable <= 1'b0;
      hresp   <= 1'b0;

      case (state)
        ST_IDLE: begin
          hreadyout <= 1'b1;
          if (req) begin
            if (mapped && size_ok) begin
              t_addr_q  <= haddr;
              t_wdata_q <= hwdata;
              t_write_q <= hwrite;
              t_strb_q  <= dec_strb;
              psel      <= 1'b1;
              penable   <= 1'b0;
              pwrite    <= hwrite;
              paddr     <= {haddr[31:2], 2'b00};
              pwdata    <= hwdata;
              pstrb     <= hwrite ? dec_strb : 4'd0;
              pprot     <= 3'd0;
              hreadyout <= 1'b0;
              state     <= ST_SETUP;
            end else begin
              hreadyout <= 1'b0;
              hresp     <= 1'b1;
              state     <= ST_ERR1;
            end
          end
        end

        ST_SETUP: begin
          psel      <= 1'b1;
          penable   <= 1'b1;
          pwrite    <= t_write_q;
          paddr     <= cur_apb_addr;
          pwdata    <= t_wdata_q;
          pstrb     <= cur_strb;
          pprot     <= 3'd0;
          hreadyout <= 1'b0;
          state     <= ST_ACCESS;
        end

        ST_ACCESS: begin
          psel      <= 1'b1;
          penable   <= 1'b1;
          pwrite    <= t_write_q;
          paddr     <= cur_apb_addr;
          pwdata    <= t_wdata_q;
          pstrb     <= cur_strb;
          pprot     <= 3'd0;
          hreadyout <= 1'b0;
          if (pready) begin
            psel    <= 1'b0;
            penable <= 1'b0;
            if (pslverr) begin
              hresp     <= 1'b1;
              hreadyout <= 1'b0;
              state     <= ST_ERR1;
            end else begin
              if (!t_write_q)
                hrdata <= prdata;
              hreadyout <= 1'b1;
              pend_valid_q <= req;
              if (req) begin
                pend_addr_q  <= haddr;
                pend_wdata_q <= hwdata;
                pend_write_q <= hwrite;
                pend_strb_q  <= dec_strb;
                pend_err_q   <= !(mapped && size_ok);
              end
              state <= ST_ACC_DONE;
            end
          end
        end

        ST_ACC_DONE: begin
          psel      <= 1'b0;
          penable   <= 1'b0;
          if (!pend_valid_q) begin
            hreadyout <= 1'b1;
            state     <= ST_IDLE;
          end else if (pend_err_q) begin
            hreadyout <= 1'b0;
            hresp     <= 1'b1;
            state     <= ST_ERR1;
          end else begin
            // start first APB cycle of the accepted request
            t_addr_q  <= pend_addr_q;
            t_wdata_q <= pend_wdata_q;
            t_write_q <= pend_write_q;
            t_strb_q  <= pend_strb_q;
            psel      <= 1'b1;
            penable   <= 1'b0;
            pwrite    <= pend_write_q;
            paddr     <= {pend_addr_q[31:2], 2'b00};
            pwdata    <= pend_wdata_q;
            pstrb     <= pend_write_q ? pend_strb_q : 4'd0;
            pprot     <= 3'd0;
            hreadyout <= 1'b0;
            state     <= ST_SETUP;
          end
        end

        ST_ERR1: begin
          hreadyout <= 1'b0;
          hresp     <= 1'b1;
          state     <= ST_ERR2;
        end

        ST_ERR2: begin
          hreadyout <= 1'b1;
          hresp     <= 1'b1;
          state     <= ST_IDLE;
        end

        default: state <= ST_IDLE;
      endcase
    end
  end

endmodule

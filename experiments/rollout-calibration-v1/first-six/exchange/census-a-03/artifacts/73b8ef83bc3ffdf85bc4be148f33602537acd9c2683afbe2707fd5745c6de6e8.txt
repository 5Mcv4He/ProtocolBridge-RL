// Project-owned finite converter. Generated constants are part of the contract.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

  typedef enum logic [2:0] {
    ST_IDLE, ST_SETUP, ST_ACCESS, ST_OK, ST_ERR1, ST_ERR2
  } state_t;

  state_t state;
  logic        saved_write;
  logic [31:0] saved_addr;
  logic [3:0]  saved_strb;
  logic [31:0] saved_wdata;
  logic [31:0] saved_rdata;
  logic        address_is_supported;

  always_comb begin
    address_is_supported = (haddr[31:4] == 28'hffff_fff) &&
                           (hsize == 3'd2);
  end

  always_comb begin
    hreadyout = 1'b1;
    hresp     = 1'b0;
    hrdata    = 32'b0;
    psel      = 1'b0;
    penable   = 1'b0;
    pwrite    = 1'b0;
    paddr     = 32'b0;
    pwdata    = 32'b0;
    pstrb     = 4'b0;
    pprot     = 3'b000;

    case (state)
      ST_SETUP: begin
        psel    = 1'b1;
        pwrite  = saved_write;
        paddr   = saved_addr;
        pwdata  = saved_wdata;
        pstrb   = saved_write ? saved_strb : 4'b0000;
      end

      ST_ACCESS: begin
        psel    = 1'b1;
        penable = 1'b1;
        pwrite  = saved_write;
        paddr   = saved_addr;
        pwdata  = saved_wdata;
        pstrb   = saved_write ? saved_strb : 4'b0000;
      end

      ST_OK: begin
        hreadyout = 1'b1;
        hresp     = 1'b0;
        hrdata    = saved_rdata;
      end

      ST_ERR1: begin
        hreadyout = 1'b0;
        hresp     = 1'b1;
      end

      ST_ERR2: begin
        hreadyout = 1'b1;
        hresp     = 1'b1;
      end

      default: begin
        hreadyout = 1'b1;
        hresp     = 1'b0;
        hrdata    = 32'b0;
      end
    endcase
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      state       <= ST_IDLE;
      saved_write <= 1'b0;
      saved_addr  <= 32'b0;
      saved_strb  <= 4'b0;
      saved_wdata <= 32'b0;
      saved_rdata <= 32'b0;
    end else begin
      case (state)
        ST_IDLE: begin
          if (hsel && htrans[1]) begin
            if (address_is_supported) begin
              saved_write <= hwrite;
              saved_addr  <= (haddr - 32'hffff_fff0) & 32'hffff_fffc;
              saved_strb  <= 4'b1111;
              state       <= ST_SETUP;
            end else begin
              state <= ST_ERR1;
            end
          end
        end

        // The AHB data phase begins immediately after acceptance. Capture WDATA
        // at its first edge, which is also the edge entering the APB setup state.
        ST_SETUP: begin
          if (saved_write)
            saved_wdata <= hwdata;
          state <= ST_ACCESS;
        end

        ST_ACCESS: begin
          if (pready) begin
            if (pslverr) begin
              state <= ST_ERR1;
            end else begin
              if (!saved_write)
                saved_rdata <= prdata;
              state <= ST_OK;
            end
          end
        end

        ST_OK:    state <= ST_IDLE;
        ST_ERR1:  state <= ST_ERR2;
        ST_ERR2:  state <= ST_IDLE;
        default:  state <= ST_IDLE;
      endcase
    end
  end

endmodule

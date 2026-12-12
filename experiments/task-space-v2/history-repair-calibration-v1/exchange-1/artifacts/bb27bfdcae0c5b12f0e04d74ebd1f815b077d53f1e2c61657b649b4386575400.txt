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
    ST_IDLE, ST_SETUP, ST_ACCESS, ST_ERR1, ST_ERR2
  } state_t;

  state_t state;
  logic [31:0] rdata_q;
  logic        write_q;

  wire req = hsel & htrans[1];

  logic [31:0] off;
  logic        mapped;
  logic [1:0]  lsel;
  logic [3:0]  dec_strb;
  logic        size_ok;

  always_comb begin
    off     = haddr - BASE;
    mapped  = (haddr >= BASE) && (haddr < LIMIT);
    size_ok = (hsize == 3'd1) || (hsize == 3'd2) || (hsize == 3'd4);
    lsel    = off[1:0];
    case (lsel)
      2'd0:    dec_strb = 4'b0001;
      2'd1:    dec_strb = 4'b0010;
      2'd2:    dec_strb = 4'b0100;
      default: dec_strb = 4'b1000;
    endcase
  end

  logic [31:0] word_addr;
  assign word_addr = {haddr[31:2], 2'b00};

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      state     <= ST_IDLE;
      write_q   <= 1'b0;
      rdata_q   <= 32'd0;
      hreadyout <= 1'b1;
      hresp     <= 1'b0;
      hrdata    <= 32'd0;
      psel      <= 1'b0;
      penable   <= 1'b0;
      pwrite    <= 1'b0;
      paddr     <= 32'd0;
      pwdata    <= 32'd0;
      pstrb     <= 4'd0;
      pprot     <= 3'd0;
    end else begin
      psel    <= 1'b0;
      penable <= 1'b0;
      hresp   <= 1'b0;

      case (state)
        ST_IDLE: begin
          hreadyout <= 1'b1;
          if (req) begin
            if (mapped && size_ok) begin
              psel      <= 1'b1;
              penable   <= 1'b0;
              pwrite    <= hwrite;
              paddr     <= word_addr;
              pwdata    <= hwdata;
              pstrb     <= hwrite ? dec_strb : 4'd0;
              pprot     <= 3'd0;
              write_q   <= hwrite;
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
          hreadyout <= 1'b0;
          state     <= ST_ACCESS;
        end

        ST_ACCESS: begin
          psel      <= 1'b1;
          penable   <= 1'b1;
          hreadyout <= 1'b0;
          if (pready) begin
            psel    <= 1'b0;
            penable <= 1'b0;
            if (pslverr) begin
              hresp     <= 1'b1;
              hreadyout <= 1'b0;
              state     <= ST_ERR1;
            end else begin
              if (!write_q)
                hrdata <= prdata;
              hreadyout <= 1'b1;
              state     <= ST_IDLE;
            end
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

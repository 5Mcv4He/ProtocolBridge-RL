module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

 localparam logic [2:0] IDLE   = 3'd0,
                        SETUP  = 3'd1,
                        ACCESS = 3'd2,
                        WERR0  = 3'd3,
                        WERR1  = 3'd4,
                        BERR0  = 3'd5,
                        BERR1  = 3'd6;

 logic [2:0] state;
 logic        dir, err, good_rdata, pending;
 logic        pend_dir, pend_good;
 logic [31:0] pend_addr, pend_wdata, pend_rdata;
 logic [3:0]  pend_strb;
 logic [31:0] addr_q, wdata_q, rdata_q;
 logic [3:0]  strb_q;

 wire w = hsel && htrans[1];
 wire mapped = (haddr >= 32'h0001fff0) && (haddr < 32'h00020014);
 wire size_ok = (hsize <= 3'd2);
 wire good_req = mapped && size_ok;
 wire [31:0] offset = haddr - 32'h0001fff0;
 wire [3:0] transfer_strb = (hsize == 3'd0) ? (4'b0001 << offset[1:0]) :
                            (hsize == 3'd1) ? (4'b0011 << offset[1:0]) : 4'b1111;

 always_comb begin
  hreadyout = 1'b1;
  hresp     = 1'b0;
  psel      = 1'b0;
  penable   = 1'b0;
  pwrite    = dir;
  paddr     = addr_q;
  pwdata    = wdata_q;
  pstrb     = dir ? strb_q : 4'd0;
  pprot     = 3'd0;
  hrdata    = good_rdata ? rdata_q : 32'd0;

  case (state)
   SETUP:  psel = 1'b1;
   ACCESS: begin psel = 1'b1; penable = 1'b1; end
   WERR0:  begin hreadyout = 1'b0; hresp = 1'b1; end
   WERR1:  begin hreadyout = 1'b1; hresp = 1'b1; end
   BERR0:  begin hreadyout = 1'b0; hresp = 1'b1; end
   BERR1:  begin hreadyout = 1'b1; hresp = 1'b1; end
   default: begin end
  endcase
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   state      <= IDLE;
   dir        <= 1'b0;
   addr_q     <= 32'd0;
   wdata_q    <= 32'd0;
   rdata_q    <= 32'd0;
   strb_q     <= 4'd0;
   err        <= 1'b0;
   good_rdata <= 1'b0;
   pending    <= 1'b0;
   pend_dir   <= 1'b0;
   pend_good  <= 1'b0;
   pend_addr  <= 32'd0;
   pend_wdata <= 32'd0;
   pend_rdata <= 32'd0;
   pend_strb  <= 4'd0;
  end else begin
   // Capture an address phase while this cycle cannot itself be its data
   // response cycle.  This is used only for the inserted ERROR wait cycle.
   if ((state == ACCESS && !pready) ||
       (state == WERR0) || (state == BERR0)) begin
    if (w) begin
     pending    <= 1'b1;
     pend_dir   <= hwrite;
     pend_good  <= good_req;
     pend_addr  <= {haddr[31:2], 2'b00};
     pend_wdata <= hwdata;
     pend_strb  <= transfer_strb;
    end
   end

   case (state)
    IDLE: begin
     if (w && hreadyout) begin
      dir        <= hwrite;
      addr_q     <= {haddr[31:2], 2'b00};
      wdata_q    <= wdata_q;
      strb_q     <= transfer_strb;
      rdata_q    <= 32'd0;
      good_rdata <= 1'b0;
      if (good_req) begin
       state <= SETUP;
       err   <= 1'b0;
      end else begin
       state <= BERR0;
       err   <= 1'b1;
      end
     end
    end

    SETUP: begin
     state <= ACCESS;
    end

    ACCESS: begin
     if (pready) begin
      if (pslverr) begin
       err        <= 1'b1;
       good_rdata <= 1'b0;
       rdata_q    <= 32'd0;
       state      <= dir ? WERR0 : BERR0;
      end else if (dir) begin
       err        <= 1'b0;
       good_rdata <= 1'b0;
       rdata_q    <= 32'd0;
       state      <= IDLE;
      end else begin
       err        <= 1'b0;
       good_rdata <= 1'b1;
       rdata_q    <= prdata;
       state      <= IDLE;
      end
      pending <= 1'b0;
     end
    end

    WERR0, BERR0: begin
     if (state == WERR0) state <= WERR1;
     else                state <= BERR1;
    end

    WERR1, BERR1: begin
     if (pending || w) begin
      if (pending) begin
       dir        <= pend_dir;
       addr_q     <= pend_addr;
       wdata_q    <= pend_wdata;
       strb_q     <= pend_strb;
       rdata_q    <= 32'd0;
       good_rdata <= 1'b0;
       if (pend_good) begin
        state <= SETUP;
        err   <= 1'b0;
       end else begin
        state <= BERR0;
        err   <= 1'b1;
       end
       pending <= 1'b0;
      end else begin
       dir        <= hwrite;
       addr_q     <= {haddr[31:2], 2'b00};
       wdata_q    <= pend_wdata;
       strb_q     <= pend_strb;
       rdata_q    <= 32'd0;
       good_rdata <= 1'b0;
       if (good_req) begin
        state <= SETUP;
        err   <= 1'b0;
       end else begin
        state <= BERR0;
        err   <= 1'b1;
       end
      end
     end else begin
      pending <= 1'b0;
      state   <= IDLE;
     end
    end

    default: state <= IDLE;
   endcase
  end
 end
endmodule

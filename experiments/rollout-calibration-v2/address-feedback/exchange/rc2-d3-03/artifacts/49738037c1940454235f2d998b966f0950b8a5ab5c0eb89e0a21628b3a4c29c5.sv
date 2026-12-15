// Project-owned finite converter. Generated constants are part of the contract.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata, input logic hwrite, input logic[2:0]hsize,
 output logic hreadyout,hresp, output logic[31:0]hrdata,
 output logic psel,penable,pwrite, output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb, output logic[2:0]pprot,
 input logic pready,pslverr, input logic[31:0]prdata);

 localparam logic [31:0] BASE  = 32'h0000_100c;
 localparam logic [31:0] LIMIT = 32'h0000_2010;

 localparam logic [2:0] IDLE    = 3'd0;
 localparam logic [2:0] WDATA   = 3'd1;
 localparam logic [2:0] SETUP   = 3'd2;
 localparam logic [2:0] ACCESS  = 3'd3;
 localparam logic [2:0] RESP_OK = 3'd4;
 localparam logic [2:0] ERR1    = 3'd5;
 localparam logic [2:0] ERR2    = 3'd6;

 logic [2:0] state;

 logic [31:0] paddr_r, pwdata_r, rdata_r;
 logic        pwrite_r;
 logic [3:0]  pstrb_r;

 wire accept = hsel && htrans[1] && hreadyout;
 wire mapped = (haddr >= BASE) && (haddr < LIMIT);
 wire good_size = (hsize == 3'd0) || (hsize == 3'd1) || (hsize == 3'd2);
 wire request_ok = mapped && good_size;
 wire [31:0] local_off = haddr - BASE;
 wire [31:0] word_addr = BASE + {local_off[31:2], 2'b00};
 wire [1:0] lane_off = haddr[1:0];

 logic [3:0] lanes;
 always_comb begin
   lanes = 4'b0000;
   case (hsize)
     3'd0: lanes = 4'b0001 << lane_off;
     3'd1: lanes = 4'b0011 << lane_off;
     3'd2: lanes = 4'b1111;
     default: lanes = 4'b0000;
   endcase
 end

 function automatic logic [31:0] lane_mask(input logic [3:0] st);
   begin
     lane_mask = {{8{st[3]}}, {8{st[2]}}, {8{st[1]}}, {8{st[0]}}};
   end
 endfunction

 always_comb begin
   hreadyout = 1'b1;
   hresp     = 1'b0;
   hrdata    = rdata_r;
   psel      = 1'b0;
   penable   = 1'b0;
   pwrite    = 1'b0;
   paddr     = 32'b0;
   pwdata    = 32'b0;
   pstrb     = 4'b0;
   pprot     = 3'b0;
   case (state)
     IDLE: begin
       hreadyout = 1'b1;
     end
     WDATA: begin
       // The first cycle following a write address phase is its AHB data phase.
       hreadyout = 1'b1;
     end
     SETUP: begin
       hreadyout = 1'b0;
       psel      = 1'b1;
       penable   = 1'b0;
       pwrite    = pwrite_r;
       paddr     = paddr_r;
       pwdata    = pwdata_r;
       pstrb     = pwrite_r ? pstrb_r : 4'b0000;
     end
     ACCESS: begin
       hreadyout = 1'b0;
       psel      = 1'b1;
       penable   = 1'b1;
       pwrite    = pwrite_r;
       paddr     = paddr_r;
       pwdata    = pwdata_r;
       pstrb     = pwrite_r ? pstrb_r : 4'b0000;
     end
     RESP_OK: begin
       hreadyout = 1'b1;
       hresp     = 1'b0;
     end
     ERR1: begin
       hreadyout = 1'b0;
       hresp     = 1'b1;
     end
     ERR2: begin
       hreadyout = 1'b1;
       hresp     = 1'b1;
     end
     default: begin
       hreadyout = 1'b1;
     end
   endcase
 end

 always_ff @(posedge clk) begin
   if (!rst_n) begin
     state    <= IDLE;
     paddr_r  <= 32'b0;
     pwdata_r <= 32'b0;
     pwrite_r <= 1'b0;
     pstrb_r  <= 4'b0000;
     rdata_r  <= 32'b0;
   end else begin
     case (state)
       IDLE: begin
         if (accept) begin
           if (!request_ok) begin
             state <= ERR1;
           end else begin
             paddr_r  <= word_addr;
             pwrite_r <= hwrite;
             pstrb_r  <= lanes;
             if (hwrite) begin
               state <= WDATA;
             end else begin
               state <= SETUP;
             end
           end
         end
       end
       WDATA: begin
         pwdata_r <= hwdata & lane_mask(pstrb_r);
         state    <= SETUP;
       end
       SETUP: begin
         state <= ACCESS;
       end
       ACCESS: begin
         if (pready) begin
           if (pslverr) begin
             state <= ERR1;
           end else begin
             if (!pwrite_r) begin
               rdata_r <= prdata;
             end
             state <= RESP_OK;
           end
         end
       end
       RESP_OK: begin
         if (accept) begin
           if (!request_ok) begin
             state <= ERR1;
           end else begin
             paddr_r  <= word_addr;
             pwrite_r <= hwrite;
             pstrb_r  <= lanes;
             if (hwrite) begin
               state <= WDATA;
             end else begin
               state <= SETUP;
             end
           end
         end else begin
           state <= IDLE;
         end
       end
       ERR1: begin
         state <= ERR2;
       end
       ERR2: begin
         if (accept) begin
           if (!request_ok) begin
             state <= ERR1;
           end else begin
             paddr_r  <= word_addr;
             pwrite_r <= hwrite;
             pstrb_r  <= lanes;
             if (hwrite) begin
               state <= WDATA;
             end else begin
               state <= SETUP;
             end
           end
         end else begin
           state <= IDLE;
         end
       end
       default: begin
         state <= IDLE;
       end
     endcase
   end
 end

endmodule

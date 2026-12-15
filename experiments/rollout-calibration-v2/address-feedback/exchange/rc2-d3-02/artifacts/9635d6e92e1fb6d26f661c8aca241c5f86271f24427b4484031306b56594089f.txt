// Project-owned finite converter. Generated constants are part of the contract.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

 localparam logic [31:0] BASE = 32'h0000_100c;
 localparam logic [31:0] LIMIT = 32'h0000_2010;

 localparam logic [3:0] IDLE  = 4'd0,
                        SETUP = 4'd1,
                        ACCESS = 4'd2,
                        ERR1  = 4'd3,
                        ERR2  = 4'd4,
                        DATA  = 4'd5;

 logic [3:0] state;

 logic [31:0] paddr_r, pwdata_r;
 logic        pwrite_r;
 logic [3:0]  pstrb_r;
 logic [31:0] rdata_r;

 logic        mapped, good_size, accept, request_ok;
 assign mapped = (haddr >= BASE) && (haddr < LIMIT);
 assign good_size = (hsize <= 3'd2);
 assign accept = hsel && htrans[1] && hreadyout;
 assign request_ok = mapped && good_size;

 logic [31:0] local_off;
 logic [31:0] word_addr;
 logic [1:0]  lane_off;
 assign local_off = haddr - BASE;
 assign word_addr = BASE + {local_off[31:2], 2'b00};
 assign lane_off = haddr[1:0];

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
     SETUP: begin
       hreadyout = 1'b0;
       psel      = 1'b1;
       penable   = 1'b0;
       pwrite    = pwrite_r;
       paddr     = paddr_r;
       pwdata    = pwdata_r;
       pstrb     = pwrite_r ? pstrb_r : 4'b0;
     end
     ACCESS: begin
       hreadyout = 1'b0;
       psel      = 1'b1;
       penable   = 1'b1;
       pwrite    = pwrite_r;
       paddr     = paddr_r;
       pwdata    = pwdata_r;
       pstrb     = pwrite_r ? pstrb_r : 4'b0;
     end
     ERR1: begin
       hreadyout = 1'b0;
       hresp     = 1'b1;
     end
     ERR2: begin
       hreadyout = 1'b1;
       hresp     = 1'b1;
     end
     DATA: begin
       hreadyout = 1'b1;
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
     pstrb_r  <= 4'b0;
     rdata_r  <= 32'b0;
   end else begin
     case (state)
       IDLE: begin
         if (accept) begin
           if (request_ok) begin
             paddr_r  <= word_addr;
             pwdata_r <= hwdata;
             pwrite_r <= hwrite;
             pstrb_r  <= lanes;
             state    <= SETUP;
           end else begin
             state <= ERR1;
           end
         end
       end
       SETUP: begin
         state <= ACCESS;
       end
       ACCESS: begin
         if (pready) begin
           if (pslverr) begin
             state <= ERR1;
           end else begin
             if (!pwrite_r) rdata_r <= prdata;
             state <= DATA;
           end
         end
       end
       DATA: begin
         state <= IDLE;
       end
       ERR1: begin
         state <= ERR2;
       end
       ERR2: begin
         state <= IDLE;
       end
       default: begin
         state <= IDLE;
       end
     endcase
   end
 end

endmodule

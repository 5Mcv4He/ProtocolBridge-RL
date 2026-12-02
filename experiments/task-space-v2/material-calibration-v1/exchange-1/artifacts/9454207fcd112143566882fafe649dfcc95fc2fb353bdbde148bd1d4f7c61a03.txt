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

 localparam logic [2:0] IDLE = 3'd0, WAIT_DATA = 3'd1, SETUP = 3'd2,
                        ACCESS = 3'd3, ERR1 = 3'd4, ERR2 = 3'd5;

 logic [2:0] state;

 logic [31:0] addr_r, wdata_r;
 logic        write_r;
 logic [1:0]  size_r;
 logic        err_pending;
 logic [1:0]  err_cnt;

 logic [31:0] paddr_r, pwdata_r;
 logic        pwrite_r;
 logic [3:0]  pstrb_r;
 logic [31:0] rdata_r;

 wire mapped = (haddr >= BASE) && (haddr < LIMIT);
 wire good_size = (hsize == 3'd0) || (hsize == 3'd1) || (hsize == 3'd2);
 wire accept = hsel && htrans[1] && hreadyout;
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
       hreadyout = !err_pending;
       hresp     = err_pending;
     end
     WAIT_DATA: begin
       hreadyout = 1'b0;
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
     default: begin
       hreadyout = 1'b1;
     end
   endcase
 end

 always_ff @(posedge clk or negedge rst_n) begin
   if (!rst_n) begin
     state       <= IDLE;
     addr_r      <= 32'b0;
     wdata_r     <= 32'b0;
     write_r     <= 1'b0;
     size_r      <= 2'b0;
     err_pending <= 1'b0;
     err_cnt     <= 2'b0;
     paddr_r     <= 32'b0;
     pwdata_r    <= 32'b0;
     pwrite_r    <= 1'b0;
     pstrb_r     <= 4'b0;
     rdata_r     <= 32'b0;
   end else begin
     case (state)
       IDLE: begin
         if (err_pending) begin
           if (err_cnt == 2'd0) begin
             err_cnt     <= 2'd1;
             err_pending <= 1'b1;
             state       <= ERR1;
           end else begin
             err_cnt     <= 2'd0;
             err_pending <= 1'b0;
             state       <= IDLE;
           end
         end else if (accept) begin
           if (request_ok) begin
             paddr_r  <= word_addr;
             pwdata_r <= hwdata;
             pwrite_r <= hwrite;
             pstrb_r  <= lanes;
             addr_r   <= haddr;
             wdata_r  <= hwdata;
             write_r  <= hwrite;
             size_r   <= hsize[1:0];
             state    <= SETUP;
           end else begin
             err_cnt     <= 2'd1;
             err_pending <= 1'b1;
             state       <= ERR1;
           end
         end
       end
       WAIT_DATA: begin
         state <= SETUP;
       end
       SETUP: begin
         state <= ACCESS;
       end
       ACCESS: begin
         if (pready) begin
           if (pslverr) begin
             err_cnt     <= 2'd1;
             err_pending <= 1'b1;
             state       <= ERR1;
           end else begin
             if (!pwrite_r) rdata_r <= prdata;
             state <= IDLE;
           end
         end
       end
       ERR1: begin
         err_cnt <= 2'd2;
         state  <= ERR2;
       end
       ERR2: begin
         err_cnt     <= 2'd0;
         err_pending <= 1'b0;
         state       <= IDLE;
       end
       default: state <= IDLE;
     endcase
   end
 end

endmodule

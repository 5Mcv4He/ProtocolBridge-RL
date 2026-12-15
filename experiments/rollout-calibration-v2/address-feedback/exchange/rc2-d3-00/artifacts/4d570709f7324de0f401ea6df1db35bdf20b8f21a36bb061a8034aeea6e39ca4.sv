// Project-owned finite converter. Generated constants are part of the contract.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

 localparam logic [31:0] BASE  = 32'h0000_100c;
 localparam logic [31:0] LIMIT = 32'h0000_2010;

 // There is always at most one AHB data phase in progress.  `pending`
 // distinguishes the normal data phase (which may overlap an APB request)
 // from a legal gap cycle, while `state` describes APB and error cycles.
 localparam logic [2:0] IDLE   = 3'd0,
                        SETUP  = 3'd1,
                        ACCESS = 3'd2,
                        ERR1   = 3'd3,
                        ERR2   = 3'd4;

 logic [2:0] state;
 logic       pending;

 // Address-phase capture.
 logic        pending_write;
 logic        pending_ok;
 logic [31:0] pending_addr;
 logic [3:0]  pending_strobe;

 // APB request capture (write data belongs to the AHB data phase).
 logic        apb_write;
 logic [31:0] apb_addr;
 logic [31:0] apb_wdata;
 logic [3:0]  apb_strobe;
 logic [31:0] rdata_r;

 wire address_ok = (haddr >= BASE) && (haddr < LIMIT);
 wire good_size  = (hsize == 3'd0) || (hsize == 3'd1) || (hsize == 3'd2);
 wire request_ok = address_ok && good_size;
 wire accept     = hsel && htrans[1] && hreadyout;

 wire [31:0] local_off = haddr - BASE;
 wire [31:0] decoded_word = BASE + {local_off[31:2], 2'b00};
 wire [1:0]  decoded_lane = haddr[1:0];

 logic [3:0] decoded_strobe;
 always_comb begin
   case (hsize)
     3'd0:    decoded_strobe = 4'b0001 << decoded_lane;
     3'd1:    decoded_strobe = 4'b0011 << decoded_lane;
     3'd2:    decoded_strobe = 4'b1111;
     default: decoded_strobe = 4'b0000;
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
   pprot     = 3'b000;

   case (state)
     SETUP: begin
       // The pending AHB data phase waits while the APB request is issued.
       hreadyout = 1'b0;
       psel      = 1'b1;
       penable   = 1'b0;
       pwrite    = apb_write;
       paddr     = apb_addr;
       pwdata    = apb_wdata;
       pstrb     = apb_write ? apb_strobe : 4'b0000;
     end

     ACCESS: begin
       hreadyout = 1'b0;
       psel      = 1'b1;
       penable   = 1'b1;
       pwrite    = apb_write;
       paddr     = apb_addr;
       pwdata    = apb_wdata;
       pstrb     = apb_write ? apb_strobe : 4'b0000;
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
       // IDLE is normal AHB ready-and-okay.  It is also the cycle in which
       // a new address may be accepted, including immediately after a
       // successful APB completion.
       hreadyout = 1'b1;
     end
   endcase
 end

 always_ff @(posedge clk) begin
   if (!rst_n) begin
     state          <= IDLE;
     pending        <= 1'b0;
     pending_write  <= 1'b0;
     pending_ok     <= 1'b0;
     pending_addr   <= 32'b0;
     pending_strobe <= 4'b0;
     apb_write      <= 1'b0;
     apb_addr       <= 32'b0;
     apb_wdata      <= 32'b0;
     apb_strobe     <= 4'b0;
     rdata_r        <= 32'b0;
   end else begin
     case (state)
       IDLE: begin
         if (pending) begin
           // Close the current AHB data phase. Its completion was indicated
           // by HREADY=1 during this cycle. HWDATA is now the write data.
           apb_write  <= pending_write;
           apb_wdata  <= hwdata;
           pending    <= 1'b0;
           if (pending_ok)
             state <= SETUP;
           else
             state <= ERR1;

           // A transfer may also have its address phase accepted on this
           // same edge. Save it for the next data phase.
           if (accept) begin
             pending        <= 1'b1;
             pending_write  <= hwrite;
             pending_ok     <= request_ok;
             pending_addr   <= decoded_word;
             pending_strobe <= decoded_strobe;
           end
         end else if (accept) begin
           pending        <= 1'b1;
           pending_write  <= hwrite;
           pending_ok     <= request_ok;
           pending_addr   <= decoded_word;
           pending_strobe <= decoded_strobe;
         end
       end

       SETUP: begin
         // Exactly one Setup cycle is visible before Access starts.
         state <= ACCESS;
       end

       ACCESS: begin
         if (pready) begin
           if (pslverr) begin
             state <= ERR1;
           end else begin
             if (!apb_write)
               rdata_r <= prdata;
             state <= IDLE;
           end
         end
       end

       ERR1: begin
         // First data-phase cycle of an AHB ERROR response.
         state <= ERR2;
       end

       ERR2: begin
         // Second ERROR cycle (HRESP=1, HREADY=1).  The transfer completes
         // here; an address present in this cycle is only sampled on the
         // following edge.
         state <= IDLE;
       end

       default: begin
         state <= IDLE;
       end
     endcase
   end
 end

endmodule

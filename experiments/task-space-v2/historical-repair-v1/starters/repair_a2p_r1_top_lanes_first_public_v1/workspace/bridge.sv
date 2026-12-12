// Finite AHB-Lite to APB4 converter.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

 localparam logic [31:0] BASE = 32'hffff0000;

 typedef enum logic [2:0] {
   S_IDLE,   // no outstanding transfer
   S_SETUP,  // APB setup cycle
   S_ACCESS, // APB access cycle
   S_ERR1,   // error data phase, HREADY=0
   S_ERR2    // error data phase, HREADY=1
 } state_t;

 state_t state, nstate;

 // Captured request
 logic [31:0] addr_q;
 logic [31:0] wdata_q;
 logic        write_q;
 logic [3:0]  strb_q;
 logic        err_q;
 logic [31:0] rdata_q;

 // Request acceptance qualified
 wire accept = (state == S_IDLE) && hsel && htrans[1];
 wire in_range = (haddr >= BASE); // upper bound implied by 32-bit wrap
 wire size_ok = (hsize <= 3'd2);
 wire mapped = accept && size_ok && in_range;

 // Word-aligned APB address
 wire [31:0] word_addr = {haddr[31:2], 2'b00};
 // Byte lane strobe from size and low address bits
 wire [3:0] lane_strb = (hsize == 3'd2) ? 4'b1111 :
                        (hsize == 3'd1) ? (haddr[1] ? 4'b1100 : 4'b0011) :
                                          (haddr[1:0] == 2'd0 ? 4'b0001 :
                                           haddr[1:0] == 2'd1 ? 4'b0010 :
                                           haddr[1:0] == 2'd2 ? 4'b0100 : 4'b1000);

 always_comb begin
   nstate = state;
   case (state)
     S_IDLE: begin
       if (accept && !(size_ok && in_range)) nstate = S_ERR1;
       else if (mapped)                    nstate = S_SETUP;
     end
     S_SETUP:  nstate = S_ACCESS;
     S_ACCESS: if (pready) nstate = (pslverr || err_q) ? S_ERR1 : S_IDLE;
     S_ERR1:   nstate = S_ERR2;
     S_ERR2:   nstate = S_IDLE;
     default:  nstate = S_IDLE;
   endcase
 end

 always_ff @(posedge clk or negedge rst_n) begin
   if (!rst_n) begin
     state    <= S_IDLE;
     addr_q   <= 32'b0;
     wdata_q  <= 32'b0;
     write_q  <= 1'b0;
     strb_q   <= 4'b0;
     err_q    <= 1'b0;
     rdata_q  <= 32'b0;
   end else begin
     state <= nstate;
     if (accept) begin
       addr_q  <= haddr;
       write_q <= hwrite;
       err_q   <= !(size_ok && in_range);
       if (hwrite) begin
         wdata_q <= hwdata;
         strb_q  <= lane_strb;
       end else begin
         wdata_q <= 32'b0;
         strb_q  <= 4'b0000;
       end
     end
     // Write data belongs to the data phase: capture on data-phase entry
     if (state == S_SETUP && write_q) begin
       wdata_q <= hwdata;
       // strobes already captured at address phase
     end
     if (state == S_ACCESS && pready && !(pslverr || err_q) && !write_q)
       rdata_q <= prdata;
   end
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
   pprot     = 3'b0;

   case (state)
     S_IDLE: begin
       // HREADY high always in IDLE; nothing on APB
     end
     S_SETUP: begin
       psel   = 1'b1;
       penable= 1'b0;
       pwrite = write_q;
       paddr  = {addr_q[31:2], 2'b00};
       pwdata = wdata_q;
       pstrb  = strb_q;
     end
     S_ACCESS: begin
       psel   = 1'b1;
       penable= 1'b1;
       pwrite = write_q;
       paddr  = {addr_q[31:2], 2'b00};
       pwdata = wdata_q;
       pstrb  = strb_q;
       if (pready && !(pslverr || err_q)) begin
         if (!write_q) hrdata = prdata;
         else          hresp  = 1'b0;
       end
     end
     S_ERR1: begin
       hreadyout = 1'b0;
       hresp     = 1'b1;
     end
     S_ERR2: begin
       hreadyout = 1'b1;
       hresp     = 1'b1;
     end
     default: begin end
   endcase
 end

endmodule

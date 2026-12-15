module bridge(
 input logic clk,
 input logic rst_n,
 input logic hsel,
 input logic [1:0] htrans,
 input logic [31:0] haddr,
 input logic [31:0] hwdata,
 input logic hwrite,
 input logic [2:0] hsize,
 output logic hreadyout,
 output logic hresp,
 output logic [31:0] hrdata,
 output logic psel,
 output logic penable,
 output logic pwrite,
 output logic [31:0] paddr,
 output logic [31:0] pwdata,
 output logic [3:0] pstrb,
 output logic [2:0] pprot,
 input logic pready,
 input logic pslverr,
 input logic [31:0] prdata);

 localparam logic [31:0] BASE  = 32'h0000100c;
 localparam logic [32:0] LIMIT = 33'd8208;

 typedef enum logic [2:0] {
   S_IDLE, S_CAPTURE, S_SETUP, S_ACCESS, S_DONE, S_ERROR1, S_ERROR2
 } state_t;
 state_t state;

 logic [31:0] addr_q;
 logic [31:0] data_q;
 logic [31:0] read_q;
 logic        write_q;
 logic [3:0]  strb_q;

 function automatic logic legal(input logic [31:0] a,
                                  input logic [2:0] s);
   logic [32:0] ending;
   begin
     ending = {1'b0, a} + (33'd1 << s);
     legal = (s <= 3'd2) &&
             ((a & ((32'd1 << s) - 32'd1)) == 32'd0) &&
             (a >= BASE) && (ending <= LIMIT);
   end
 endfunction

 always_comb begin
   psel    = (state == S_SETUP) || (state == S_ACCESS);
   penable = (state == S_ACCESS);
   paddr   = addr_q;
   pwrite  = write_q;
   pstrb   = write_q ? strb_q : 4'b0000;
   pprot   = 3'b000;

   // Inactive lanes do not update bytes because PSTRB selects the transfer's
   // addressed lanes.  Zero-filling makes those output lanes defined.
   pwdata = data_q;
   if (write_q) begin
     if (!strb_q[0]) pwdata[7:0]   = 8'h00;
     if (!strb_q[1]) pwdata[15:8]  = 8'h00;
     if (!strb_q[2]) pwdata[23:16] = 8'h00;
     if (!strb_q[3]) pwdata[31:24] = 8'h00;
   end else begin
     pwdata = 32'h00000000;
   end

   hresp     = (state == S_ERROR1) || (state == S_ERROR2);
   hreadyout = (state == S_IDLE) || (state == S_DONE) || (state == S_ERROR2);
   hrdata    = read_q;
 end

 always_ff @(posedge clk) begin
   if (!rst_n) begin
     state   <= S_IDLE;
     addr_q  <= 32'b0;
     data_q  <= 32'b0;
     read_q  <= 32'b0;
     write_q <= 1'b0;
     strb_q  <= 4'b0;
   end else begin
     case (state)
       S_IDLE, S_DONE, S_ERROR2: begin
         // The ready edge can complete one data phase and accept a new
         // address phase at the same time.
         if (hsel && htrans[1] && hreadyout) begin
           if (!legal(haddr, hsize)) begin
             state   <= S_ERROR1;
             write_q <= 1'b0;
             strb_q  <= 4'b0;
             read_q  <= 32'b0;
           end else begin
             addr_q  <= (haddr - BASE) & 32'hfffffffc;
             write_q <= hwrite;
             read_q  <= 32'b0;
             if (hwrite)
               strb_q <= ((4'b0001 << (4'd1 << hsize)) - 4'b0001)
                         << haddr[1:0];
             else
               strb_q <= 4'b0000;
             state <= hwrite ? S_CAPTURE : S_SETUP;
           end
         end else begin
           state <= S_IDLE;
         end
       end

       S_CAPTURE: begin
         // The write data phase follows the accepted address phase.
         data_q <= hwdata;
         state  <= S_SETUP;
       end

       S_SETUP: begin
         state <= S_ACCESS;
       end

       S_ACCESS: begin
         if (pready) begin
           if (pslverr) begin
             state <= S_ERROR1;
           end else begin
             if (!write_q)
               read_q <= prdata;
             state <= S_DONE;
           end
         end
       end

       S_ERROR1: begin
         state <= S_ERROR2;
       end

       default: state <= S_IDLE;
     endcase
   end
 end
endmodule

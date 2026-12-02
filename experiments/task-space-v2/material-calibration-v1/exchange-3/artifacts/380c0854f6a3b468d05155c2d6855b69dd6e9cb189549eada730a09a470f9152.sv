// Finite AHB-Lite to APB4 bridge.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

 // States: SETUP=1, ACCESS=2, ERRA=3 (HRESP=1,HREADY=0)
 logic [1:0] state;
 logic [31:0] wdata_q;
 logic [3:0] strb_q;
 logic wr_q;
 logic [31:0] paddr_q;
 logic [31:0] rdata_q;

 localparam logic [31:0] BASE = 32'h0001fff0;
 localparam logic [31:0] LIMIT = 32'h0002000c;

 wire accept = hsel && htrans[1] && hreadyout;
 wire mapped = (haddr >= BASE) && (haddr < LIMIT);
 wire size_ok = (hsize == 3'd2);
 wire [31:0] addr_word = {haddr[31:2], 2'b00};

 always_comb begin
   psel = (state == 2'd1) || (state == 2'd2);
   penable = (state == 2'd2);
   pwrite = (state != 2'd0 && state != 2'd3) ? wr_q : 1'b0;
   paddr = (state == 2'd1 || state == 2'd2) ? paddr_q : 32'h0;
   pwdata = (state == 2'd1 || state == 2'd2) ? wdata_q : 32'h0;
   pstrb = (state == 2'd1 || state == 2'd2) ? strb_q : 4'h0;
   pprot = 3'b000;
 end

 always_comb begin
   hreadyout = 1'b1;
   hresp = 1'b0;
   hrdata = rdata_q;
   if (state == 2'd1) begin
     hreadyout = 1'b0;
   end else if (state == 2'd2) begin
     hreadyout = 1'b0;
     if (pready) begin
       hreadyout = 1'b1;
       if (pslverr) hresp = 1'b1;
       else if (!wr_q) hrdata = prdata;
     end
   end else if (state == 2'd3) begin
     hresp = 1'b1;
     hreadyout = 1'b0;
   end
 end

 always_ff @(posedge clk or negedge rst_n) begin
   if (!rst_n) begin
     state <= 2'd0;
     wdata_q <= 32'h0;
     strb_q <= 4'h0;
     wr_q <= 1'b0;
     paddr_q <= 32'h0;
     rdata_q <= 32'h0;
   end else begin
     case (state)
       2'd0: begin
         rdata_q <= 32'h0;
         if (accept) begin
           if (!mapped || !size_ok) begin
             state <= 2'd3;
           end else begin
             wdata_q <= hwdata;
             wr_q <= hwrite;
             strb_q <= hwrite ? (4'b0001 << haddr[1:0]) : 4'b0000;
             paddr_q <= addr_word;
             state <= 2'd1;
           end
         end
       end
       2'd1: begin
         state <= 2'd2;
       end
       2'd2: begin
         if (pready) begin
           if (pslverr) begin
             state <= 2'd3;
           end else begin
             if (!wr_q) rdata_q <= prdata;
             state <= 2'd0;
           end
         end
       end
       2'd3: begin
         state <= 2'd0;
       end
       default: state <= 2'd0;
     endcase
   end
 end
endmodule

// Project-owned finite converter. Generated constants are part of the contract.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

 localparam logic [2:0] ST_IDLE   = 3'd0;
 localparam logic [2:0] ST_SETUP  = 3'd1;
 localparam logic [2:0] ST_ACCESS = 3'd2;
 localparam logic [2:0] ST_WRESP  = 3'd3;
 localparam logic [2:0] ST_RRESP  = 3'd4;
 localparam logic [2:0] ST_ERR0   = 3'd5;
 localparam logic [2:0] ST_ERR1   = 3'd6;

 logic [2:0]  state;
 logic [31:0] addr_q, wdata_q;
 logic [1:0]  size_q;
 logic        write_q;
 logic [31:0] rdata_q;

 function automatic logic [31:0] word_address(input logic [31:0] a);
   logic [31:0] rel;
   begin
     rel = a - 32'h00002004;
     word_address = 32'h00002004 + {rel[31:2],2'b00};
   end
 endfunction

 function automatic logic mapped(input logic [31:0] a);
   logic [31:0] off;
   logic [31:0] last;
   logic [31:0] w;
   begin
     off = a - 32'h00002004;
     w = {off[31:2],2'b00};
     case (w)
       32'd0:  last = 32'd4;
       32'd4:  last = 32'd2;
       32'd8:  last = 32'd4;
       32'd12: last = 32'd2;
       32'd16: last = 32'd2;
       default:last = 32'd0;
     endcase
     mapped = (a >= 32'h00002004) && (a < 32'h00002018) &&
              (off[1:0] == 2'b00) && (last != 0) && (off <= last);
   end
 endfunction

 function automatic logic [3:0] byte_strobes(input logic [31:0] a,
                                              input logic [1:0] sz);
   logic [1:0] lane;
   begin
     lane = a[1:0];
     case (sz)
       2'd0: byte_strobes = 4'b0001 << lane;
       2'd1: byte_strobes = 4'b0011 << {lane[1],1'b0};
       default: byte_strobes = 4'b1111;
     endcase
   end
 endfunction

 wire request_accept = hsel && htrans[1] && hreadyout;
 wire request_valid  = mapped(haddr) && (hsize <= 3'd2);

 always_comb begin
   psel    = (state == ST_SETUP) || (state == ST_ACCESS);
   penable = (state == ST_ACCESS);
   pwrite  = write_q;
   paddr   = word_address(addr_q);
   pwdata  = wdata_q;
   pstrb   = write_q ? byte_strobes(addr_q,size_q) : 4'b0000;
   pprot   = 3'b000;
 end

 always_comb begin
   hresp     = 1'b0;
   hreadyout = 1'b1;
   hrdata    = 32'b0;

   case (state)
     ST_WRESP: begin
       hreadyout = 1'b0;
     end
     ST_RRESP: begin
       hreadyout = 1'b1;
       hrdata    = rdata_q;
     end
     ST_ERR0: begin
       hreadyout = 1'b0;
       hresp     = 1'b1;
     end
     ST_ERR1: begin
       hreadyout = 1'b1;
       hresp     = 1'b1;
     end
     default: begin
       if (state == ST_IDLE && request_accept && !request_valid) begin
         hreadyout = 1'b0;
         hresp     = 1'b1;
       end else if (state == ST_ACCESS && pready && pslverr) begin
         hreadyout = 1'b0;
         hresp     = 1'b1;
       end else if (state == ST_ACCESS && pready && write_q && !pslverr) begin
         hreadyout = 1'b0;
       end
     end
   endcase
 end

 always_ff @(posedge clk) begin
   if (!rst_n) begin
     state   <= ST_IDLE;
     addr_q  <= 32'b0;
     wdata_q <= 32'b0;
     size_q  <= 2'b0;
     write_q <= 1'b0;
     rdata_q <= 32'b0;
   end else begin
     case (state)
       ST_IDLE: begin
         if (request_accept) begin
           if (request_valid) begin
             addr_q  <= haddr;
             size_q  <= hsize[1:0];
             write_q <= hwrite;
             wdata_q <= 32'b0;
             rdata_q <= 32'b0;
             state   <= ST_SETUP;
           end else begin
             state <= ST_ERR1;
           end
         end
       end

       ST_SETUP: begin
         wdata_q <= hwdata;
         state   <= ST_ACCESS;
       end

       ST_ACCESS: begin
         if (pready) begin
           if (pslverr) begin
             state <= ST_ERR1;
           end else if (write_q) begin
             state <= ST_WRESP;
           end else begin
             rdata_q <= prdata;
             state   <= ST_RRESP;
           end
         end
       end

       ST_WRESP: begin
         if (request_accept) begin
           if (request_valid) begin
             addr_q  <= haddr;
             size_q  <= hsize[1:0];
             write_q <= hwrite;
             wdata_q <= 32'b0;
             rdata_q <= 32'b0;
             state   <= ST_SETUP;
           end else begin
             state <= ST_ERR1;
           end
         end else begin
           state <= ST_IDLE;
         end
       end

       ST_RRESP: begin
         if (request_accept) begin
           if (request_valid) begin
             addr_q  <= haddr;
             size_q  <= hsize[1:0];
             write_q <= hwrite;
             wdata_q <= 32'b0;
             rdata_q <= 32'b0;
             state   <= ST_SETUP;
           end else begin
             state <= ST_ERR1;
           end
         end else begin
           state <= ST_IDLE;
         end
       end

       ST_ERR0: state <= ST_ERR1;

       ST_ERR1: begin
         if (request_accept) begin
           if (request_valid) begin
             addr_q  <= haddr;
             size_q  <= hsize[1:0];
             write_q <= hwrite;
             wdata_q <= 32'b0;
             rdata_q <= 32'b0;
             state   <= ST_SETUP;
           end else begin
             state <= ST_ERR1;
           end
         end else begin
           state <= ST_IDLE;
         end
       end

       default: state <= ST_IDLE;
     endcase
   end
 end

endmodule

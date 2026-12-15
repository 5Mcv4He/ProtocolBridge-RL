// AHB-Lite to APB4 bridge.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

 localparam logic [32:0] BASE  = 33'h00000100c;
 localparam logic [32:0] LIMIT = 33'h000002010;

 typedef enum logic [2:0] {IDLE, CAPTURE, SETUP, ACCESS, DONE,
                           ERR_LOW, ERR_HIGH} state_t;
 state_t state;

 logic [31:0] addr_q;
 logic [31:0] data_q;
 logic [31:0] read_q;
 logic        write_q;
 logic [3:0]  strb_q;

 assign psel    = (state == SETUP) || (state == ACCESS);
 assign penable = (state == ACCESS);
 assign paddr   = addr_q;
 assign pwrite  = write_q;
 assign pstrb   = strb_q;
 assign pprot   = 3'b000;
 assign pwdata  = data_q;

 assign hreadyout = (state == IDLE) || (state == DONE) || (state == ERR_HIGH);
 assign hresp     = (state == ERR_LOW) || (state == ERR_HIGH);
 assign hrdata    = read_q;

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   state   <= IDLE;
   addr_q  <= 32'b0;
   data_q  <= 32'b0;
   read_q  <= 32'b0;
   write_q <= 1'b0;
   strb_q  <= 4'b0;
  end else begin
   case (state)
    IDLE,
    DONE,
    ERR_HIGH: begin : accept
     logic [32:0] req_base;
     logic [32:0] req_end;
     logic [32:0] byte_count;
     logic        mapped;
     logic [3:0]  lane_mask;

     if (hsel && htrans[1] && hreadyout) begin
      req_base   = {1'b0, haddr};
      byte_count = 33'd1 << hsize;
      req_end    = req_base + byte_count;
      mapped     = (hsize <= 3'd2) &&
                   (req_base >= BASE) &&
                   (req_end <= LIMIT);
      lane_mask  = ((4'b0001 << (32'd1 << hsize)) - 4'b0001)
                   << haddr[1:0];

      if (!mapped) begin
       write_q <= 1'b0;
       strb_q  <= 4'b0;
       state   <= ERR_LOW;
      end else begin
       addr_q  <= (haddr - BASE) & 32'hffff_fffc;
       write_q <= hwrite;
       strb_q  <= hwrite ? lane_mask : 4'b0;
       state   <= CAPTURE;
      end
     end else begin
      state <= IDLE;
     end
    end

    CAPTURE: begin
     if (write_q)
      data_q <= hwdata & {{8{strb_q[3]}}, {8{strb_q[2]}},
                          {8{strb_q[1]}}, {8{strb_q[0]}}};
     else
      data_q <= 32'b0;
     state <= SETUP;
    end

    SETUP: begin
     state <= ACCESS;
    end

    ACCESS: begin
     if (pready) begin
      read_q <= prdata;
      if (pslverr)
       state <= ERR_LOW;
      else
       state <= DONE;
     end
    end

    ERR_LOW: begin
     state <= ERR_HIGH;
    end

    default: begin
     state <= IDLE;
    end
   endcase
  end
 end
endmodule

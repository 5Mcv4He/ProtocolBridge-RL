module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

 localparam logic [31:0] BASE = 32'h0000_100c;
 localparam logic [32:0] LIMIT = 33'h0_0000_2010;

 typedef enum logic [2:0] {
  S_IDLE, S_SETUP, S_ACCESS, S_OK, S_ERR1, S_ERR2
 } state_t;

 state_t state;
 logic [31:0] addr_q, data_q, rdata_q;
 logic write_q;
 logic [3:0] strb_q;
 logic [32:0] end_addr;
 logic legal;
 logic [3:0] lane;

 assign end_addr = {1'b0,haddr} + (33'd1 << hsize);
 assign legal = (hsize <= 3'd2) && (haddr >= BASE) && (end_addr <= LIMIT);

 always_comb begin
  case (hsize)
   3'd0: lane = 4'b0001 << haddr[1:0];
   3'd1: lane = 4'b0011 << {haddr[1],1'b0};
   3'd2: lane = 4'b1111;
   default: lane = 4'b0000;
  endcase
 end

 always_comb begin
  psel = (state == S_SETUP) || (state == S_ACCESS);
  penable = (state == S_ACCESS);
  paddr = {addr_q[31:2],2'b00};
  pwrite = write_q;
  pstrb = strb_q;
  pprot = 3'b000;
  pwdata = data_q;
  if (!strb_q[0]) pwdata[7:0] = 8'h00;
  if (!strb_q[1]) pwdata[15:8] = 8'h00;
  if (!strb_q[2]) pwdata[23:16] = 8'h00;
  if (!strb_q[3]) pwdata[31:24] = 8'h00;
  hresp = (state == S_ERR1) || (state == S_ERR2);
  hreadyout = (state != S_ERR1);
  hrdata = rdata_q;
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   state <= S_IDLE;
   addr_q <= 32'd0;
   data_q <= 32'd0;
   rdata_q <= 32'd0;
   write_q <= 1'b0;
   strb_q <= 4'b0000;
  end else begin
   case (state)
    S_IDLE, S_OK, S_ERR2: begin
     if (hsel && htrans[1]) begin
      addr_q <= haddr - BASE;
      write_q <= hwrite;
      strb_q <= hwrite ? lane : 4'b0000;
      state <= legal ? S_SETUP : S_ERR1;
     end else begin
      state <= S_IDLE;
     end
    end

    S_SETUP: begin
     data_q <= hwdata;
     state <= S_ACCESS;
    end

    S_ACCESS: begin
     data_q <= hwdata;
     if (pready) begin
      rdata_q <= prdata;
      state <= pslverr ? S_ERR1 : S_OK;
     end
    end

    S_ERR1: state <= S_ERR2;

    default: state <= S_IDLE;
   endcase
  end
 end

endmodule

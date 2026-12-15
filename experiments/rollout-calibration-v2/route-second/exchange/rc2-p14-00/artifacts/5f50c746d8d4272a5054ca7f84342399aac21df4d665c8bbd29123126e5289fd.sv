module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);

logic wait_done;
logic [31:0] reg20, reg2c;
logic setup_i, addr20, addr2c, recognized, wait_phase, complete;

assign setup_i    = psel && !penable;
assign addr20     = (paddr == 32'h00000020);
assign addr2c     = (paddr == 32'h0000002c);
assign recognized = addr20 || addr2c;
assign wait_phase = psel && penable && !wait_done;
assign complete   = psel && penable && wait_done;

assign pready  = complete;
assign pslverr = complete && !recognized;
assign prdata  = (complete && !pwrite && addr20) ? reg20 :
                 (complete && !pwrite && addr2c) ? reg2c : 32'h00000000;

always_ff @(posedge clk) begin
 if (!rst_n) begin
  wait_done <= 1'b0;
  reg20     <= 32'h12345678;
  reg2c     <= 32'haabbccdd;
 end else begin
  if (setup_i || !psel || !penable)
   wait_done <= 1'b0;
  else if (wait_phase)
   wait_done <= 1'b1;
  else if (complete)
   wait_done <= 1'b0;

  if (complete && pwrite && addr20) begin
   if (pstrb[0]) reg20[7:0]   <= pwdata[7:0];
   if (pstrb[1]) reg20[15:8]  <= pwdata[15:8];
   if (pstrb[2]) reg20[23:16] <= pwdata[23:16];
   if (pstrb[3]) reg20[31:24] <= pwdata[31:24];
  end

  if (complete && pwrite && addr2c) begin
   if (pstrb[0]) reg2c[7:0]   <= pwdata[7:0];
   if (pstrb[3]) reg2c[31:24] <= pwdata[31:24];
  end
 end
end

endmodule

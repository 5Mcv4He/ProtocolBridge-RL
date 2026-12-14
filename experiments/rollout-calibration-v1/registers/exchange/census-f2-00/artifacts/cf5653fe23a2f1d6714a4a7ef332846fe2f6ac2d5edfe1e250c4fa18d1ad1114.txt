module bridge(
 input logic clk, rst_n, psel, penable, pwrite,
 input logic [31:0] paddr, pwdata,
 input logic [3:0] pstrb,
 output logic [31:0] prdata,
 output logic pready, pslverr
);
 logic [1:0] wait_count;
 logic [31:0] reg_40;
 logic [31:0] reg_48;
 logic [31:0] reg_104;
 logic addr_40, addr_48, addr_104, mapped;

 always_comb begin
  addr_40  = (paddr == 32'h00000040);
  addr_48  = (paddr == 32'h00000048);
  addr_104 = (paddr == 32'h00000104);
  mapped   = addr_40 | addr_48 | addr_104;

  pready   = 1'b0;
  pslverr  = 1'b0;
  prdata   = 32'h00000000;

  if (psel && penable) begin
   pready  = (wait_count == 2'd2);
   pslverr = (wait_count == 2'd2) && !mapped;
   if (addr_40)
    prdata = reg_40;
   else if (addr_48)
    prdata = reg_48;
   else if (addr_104)
    prdata = reg_104;
  end
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   wait_count <= 2'd0;
   reg_40     <= 32'h31415926;
   reg_48     <= 32'h99887766;
   reg_104    <= 32'h12348765;
  end else begin
   if (psel && penable && !pready)
    wait_count <= wait_count + 2'd1;
   else
    wait_count <= 2'd0;

   if (psel && penable && pready && pwrite && addr_40) begin
    if (pstrb[0]) reg_40[7:0]   <= pwdata[7:0];
    if (pstrb[1]) reg_40[15:8]  <= pwdata[15:8];
    if (pstrb[2]) reg_40[23:16] <= pwdata[23:16];
    if (pstrb[3]) reg_40[31:24] <= pwdata[31:24];
   end
  end
 end
endmodule

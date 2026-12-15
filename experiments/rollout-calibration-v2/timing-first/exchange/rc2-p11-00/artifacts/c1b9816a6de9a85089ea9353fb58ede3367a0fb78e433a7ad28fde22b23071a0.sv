module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
 logic [31:0] word0,word1;
 logic [31:0] enabled;
 logic valid_addr;

 always_comb begin
  valid_addr = 1'b0;
  if (paddr == 32'h00000100)
   valid_addr = 1'b1;
  else if (paddr == 32'h0000010c)
   valid_addr = 1'b1;

  enabled = 32'h00000000;
  if (pstrb[0])
   enabled = enabled | 32'h000000ff;
  if (pstrb[1])
   enabled = enabled | 32'h00ff0000;

  pready = 1'b0;
  pslverr = 1'b0;
  prdata = 32'h00000000;
  if (psel && penable && rst_n) begin
   pready = 1'b1;
   if (valid_addr)
    pslverr = 1'b0;
   else
    pslverr = 1'b1;

   if (paddr == 32'h00000100)
    prdata = word0;
   else if (paddr == 32'h0000010c)
    prdata = word1;
   else
    prdata = 32'h00000000;
  end
 end

 always_ff @(posedge clk) begin
  if (rst_n == 1'b0) begin
   word0 <= 32'h5555aaaa;
   word1 <= 32'hff00ff00;
  end else if (psel && penable) begin
   if (pwrite && (paddr == 32'h00000100))
    word0 <= pwdata;
   if (pwrite && (paddr == 32'h0000010c))
    word1 <= word1 & ~(pwdata & enabled);
  end
 end
endmodule

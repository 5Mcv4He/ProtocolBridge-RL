module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
 logic [31:0] r100;
 logic [31:0] r10c;
 logic hit100;
 logic hit10c;
 logic access;
 logic [31:0] wmask;

 always_comb begin
  access = psel && penable;
  hit100 = (paddr == 32'h00000100);
  hit10c = (paddr == 32'h0000010c);

  pready = 1'b0;
  pslverr = 1'b0;
  prdata = 32'h00000000;
  if (rst_n && access) begin
   pready = 1'b1;
   pslverr = !(hit100 || hit10c);
   if (hit100)
    prdata = r100;
   else if (hit10c)
    prdata = r10c;
  end

  wmask = 32'h00000000;
  if (pstrb[0]) wmask[7:0] = 8'hff;
  if (pstrb[1]) wmask[15:8] = 8'hff;
  if (pstrb[2]) wmask[23:16] = 8'hff;
  if (pstrb[3]) wmask[31:24] = 8'hff;
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   r100 <= 32'h5555aaaa;
   r10c <= 32'hff00ff00;
  end else if (access) begin
   if (pwrite && hit100)
    r100 <= (r100 & ~wmask) | (pwdata & wmask);
   if (pwrite && hit10c)
    r10c <= r10c & ~(pwdata & wmask & 32'h00ff00ff);
  end
 end
endmodule

module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
 logic [31:0] r100;
 logic [31:0] r10c;
 logic [31:0] mask;
 logic hit100;
 logic hit10c;
 logic access;

 always_comb begin
  access = psel && penable;
  hit100 = (paddr == 32'h00000100);
  hit10c = (paddr == 32'h0000010c);

  mask = 32'h00000000;
  if (pstrb[0]) mask = mask | 32'h000000ff;
  if (pstrb[1]) mask = mask | 32'h00ff0000;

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
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   r100 <= 32'h5555aaaa;
   r10c <= 32'hff00ff00;
  end else if (access) begin
   if (pwrite && hit100)
    r100 <= pwdata;
   if (pwrite && hit10c)
    r10c <= r10c & ~(pwdata & mask);
  end
 end
endmodule

module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
 logic [31:0] r100;
 logic [31:0] r10c;
 logic access;
 logic hit100;
 logic hit10c;

 always_comb begin
  access = psel && penable;
  hit100 = (paddr == 32'h00000100);
  hit10c = (paddr == 32'h0000010c);

  pready = 1'b0;
  pslverr = 1'b0;
  prdata = 32'h00000000;
  if (rst_n && access) begin
   pready = 1'b1;
   if (hit100) begin
    prdata = r100;
    pslverr = 1'b0;
   end else if (hit10c) begin
    prdata = r10c;
    pslverr = 1'b0;
   end else begin
    prdata = 32'h00000000;
    pslverr = 1'b1;
   end
  end
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   r100 <= 32'h5555aaaa;
   r10c <= 32'hff00ff00;
  end else if (access && pready && pwrite) begin
   if (hit100) begin
    if (pstrb[0]) r100[7:0]   <= pwdata[7:0];
    if (pstrb[1]) r100[15:8]  <= pwdata[15:8];
    if (pstrb[2]) r100[23:16] <= pwdata[23:16];
    if (pstrb[3]) r100[31:24] <= pwdata[31:24];
   end else if (hit10c) begin
    if (pstrb[0]) r10c[7:0]   <= r10c[7:0]   & ~pwdata[7:0];
    if (pstrb[1]) r10c[15:8]  <= r10c[15:8]  & ~pwdata[15:8];
    if (pstrb[3]) r10c[31:24] <= r10c[31:24] & ~pwdata[31:24];
   end
  end
 end
endmodule

module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
 logic [31:0] reg0,reg1,reg2;
 logic wr0,wr1,wr2;
 logic [31:0] mask0,mask1,mask2;

 always_comb begin
  case (paddr)
   32'h00000080: begin prdata=reg0; wr0=psel && penable && pwrite; wr1=1'b0; wr2=1'b0; pslverr=1'b0; end
   32'h0000008c: begin prdata=reg1; wr0=1'b0; wr1=psel && penable && pwrite; wr2=1'b0; pslverr=1'b0; end
   32'h00000108: begin prdata=reg2; wr0=1'b0; wr1=1'b0; wr2=psel && penable && pwrite; pslverr=1'b0; end
   default: begin prdata=32'h0; wr0=1'b0; wr1=1'b0; wr2=1'b0; pslverr=1'b1; end
  endcase
  pready=psel && penable && rst_n;

  mask0={ {8{pstrb[3]}},8'h00,{8{pstrb[1]}},{8{pstrb[0]}} };
  mask1={ {8{pstrb[3]}},8'h00,{8{pstrb[1]}},8'h00 };
  mask2={ 8'h00,{8{pstrb[2]}},8'h00,{8{pstrb[0]}} };
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   reg0 <= 32'h10203040;
   reg1 <= 32'hff00ff00;
   reg2 <= 32'h00ff00ff;
  end else begin
   if (wr0)
    reg0 <= (reg0 & ~mask0) | (pwdata & mask0);
   if (wr1)
    reg1 <= reg1 & ~(pwdata & mask1);
   if (wr2)
    reg2 <= reg2 & ~(pwdata & mask2);
  end
 end
endmodule

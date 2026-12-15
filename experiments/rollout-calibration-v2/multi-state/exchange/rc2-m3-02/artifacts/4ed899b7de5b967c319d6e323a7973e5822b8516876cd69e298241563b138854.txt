module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
 logic [31:0] r100;
 logic [31:0] r10c;

 always_comb begin
  pready  = 1'b0;
  pslverr = 1'b0;
  prdata  = 32'h00000000;

  if (rst_n && psel && penable)
   pready = 1'b1;

  if (rst_n && psel && penable) begin
   case (paddr)
    32'h00000100: prdata = r100;
    32'h0000010c: prdata = r10c;
    default: begin
     prdata  = 32'h00000000;
     pslverr = 1'b1;
    end
   endcase
  end
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   r100 <= 32'h5555aaaa;
   r10c <= 32'hff00ff00;
  end else if (psel && penable && pready && pwrite) begin
   case (paddr)
    32'h00000100: begin
     if (pstrb[0]) r100[7:0]   <= pwdata[7:0];
     if (pstrb[1]) r100[15:8]  <= pwdata[15:8];
     if (pstrb[2]) r100[23:16] <= pwdata[23:16];
     if (pstrb[3]) r100[31:24] <= pwdata[31:24];
    end
    32'h0000010c: begin
     if (pstrb[0]) r10c[7:0]   <= r10c[7:0]   & ~pwdata[7:0];
     if (pstrb[3]) r10c[31:24] <= r10c[31:24] & ~pwdata[31:24];
    end
    default: begin
    end
   endcase
  end
 end
endmodule

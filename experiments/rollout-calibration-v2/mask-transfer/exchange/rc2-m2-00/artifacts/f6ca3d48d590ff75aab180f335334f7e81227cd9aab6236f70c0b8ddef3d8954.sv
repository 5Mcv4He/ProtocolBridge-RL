module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
 logic [31:0] reg_rw,reg_w1c,reg_ro;
 logic [31:0] rw_write_enable;
 logic [31:0] w1c_write_enable;
 logic mapped;

 assign mapped = (paddr == 32'hffffffe0) ||
                 (paddr == 32'hffffffe8) ||
                 (paddr == 32'hffffffec);
 assign pready = rst_n && psel && penable;
 assign pslverr = rst_n && psel && penable && !mapped;

 always_comb begin
   rw_write_enable = {
     {8{pstrb[3]}}, {8{pstrb[2]}}, {8{pstrb[1]}}, {8{pstrb[0]}}
   } & 32'ha50000a5;
   w1c_write_enable = {
     {8{pstrb[3]}}, {8{pstrb[2]}}, {8{pstrb[1]}}, {8{pstrb[0]}}
   } & 32'h01010101;

   prdata = 32'h00000000;
   if (rst_n && psel && penable) begin
     case (paddr)
       32'hffffffe0: prdata = reg_rw;
       32'hffffffe8: prdata = reg_w1c;
       32'hffffffec: prdata = reg_ro;
       default:      prdata = 32'h00000000;
     endcase
   end
 end

 always_ff @(posedge clk) begin
   if (!rst_n) begin
     reg_rw  <= 32'ha5a55a5a;
     reg_w1c <= 32'hffffffff;
     reg_ro  <= 32'h12345678;
   end else if (psel && penable && pwrite) begin
     case (paddr)
       32'hffffffe0: reg_rw <= (reg_rw & ~rw_write_enable) |
                              (pwdata & rw_write_enable);
       32'hffffffe8: reg_w1c <= reg_w1c &
                               ~(pwdata & w1c_write_enable);
       default: ;
     endcase
   end
 end
endmodule

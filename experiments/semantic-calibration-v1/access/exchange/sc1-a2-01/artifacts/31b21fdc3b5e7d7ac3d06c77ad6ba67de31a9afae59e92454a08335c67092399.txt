module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
 logic [31:0] reg_rw,reg_w1c,reg_ro;
 logic [31:0] mask_bytes;
 logic mapped;
 logic access;

 assign mapped = (paddr == 32'hffffffe0) ||
                 (paddr == 32'hffffffe8) ||
                 (paddr == 32'hffffffec);
 assign access = rst_n && psel && penable;
 assign pready = access;
 assign pslverr = access && !mapped;

 always_comb begin
   mask_bytes = {{8{pstrb[3]}}, {8{pstrb[2]}},
                 {8{pstrb[1]}}, {8{pstrb[0]}}};

   prdata = 32'h00000000;
   case (paddr)
     32'hffffffe0: prdata = reg_rw;
     32'hffffffe8: prdata = reg_w1c;
     32'hffffffec: prdata = reg_ro;
     default:      prdata = 32'h00000000;
   endcase
 end

 always_ff @(posedge clk) begin
   if (!rst_n) begin
     reg_rw  <= 32'ha5a55a5a;
     reg_w1c <= 32'hffffffff;
     reg_ro  <= 32'h12345678;
   end else if (access && pwrite) begin
     case (paddr)
       32'hffffffe0: reg_rw <= (reg_rw & ~(mask_bytes & 32'ha50000a5)) |
                              (pwdata & mask_bytes & 32'ha50000a5);
       32'hffffffe8: reg_w1c <= reg_w1c &
                               ~(pwdata & mask_bytes & 32'h01010101);
       32'hffffffec: ; // RO writes complete without changing the register.
       default: ;      // Unmapped writes complete with PSLVERR and no state change.
     endcase
   end
 end
endmodule

module bridge(
 input logic clk, rst_n, psel, penable, pwrite,
 input logic [31:0] paddr, pwdata,
 input logic [3:0] pstrb,
 output logic [31:0] prdata,
 output logic pready, pslverr
);
 logic [31:0] reg40;
 logic [31:0] reg48;
 logic [31:0] reg104;
 logic valid;
 logic [31:0] current_word;
 logic [31:0] write_mask;

 assign valid = (paddr == 32'h00000040) ||
                (paddr == 32'h00000048) ||
                (paddr == 32'h00000104);

 always_comb begin
  case (paddr)
   32'h00000040: current_word = reg40;
   32'h00000048: current_word = reg48;
   32'h00000104: current_word = reg104;
   default:      current_word = 32'h00000000;
  endcase
 end

 assign pready  = rst_n && psel && penable;
 assign pslverr = pready && !valid;
 assign prdata  = (!pready || pwrite) ? 32'h00000000 : current_word;

 assign write_mask = {
  {8{pstrb[3]}}, {8{pstrb[2]}}, {8{pstrb[1]}}, {8{pstrb[0]}}
 };

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   reg40  <= 32'h31415926;
   reg48  <= 32'h99887766;
   reg104 <= 32'h12348765;
  end else if (pready && pwrite && (paddr == 32'h00000040)) begin
   reg40 <= (reg40 & ~write_mask) | (pwdata & write_mask);
  end
 end
endmodule

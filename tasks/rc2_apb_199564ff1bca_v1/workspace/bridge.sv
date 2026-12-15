module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);

 logic [1:0] wait_count;
 logic [31:0] reg_rw;
 logic [31:0] reg_w1c_a;
 logic [31:0] reg_w1c_b;

 logic mapped;
 logic [31:0] selected;
 logic [31:0] mask;
 logic [3:0] byte_mask;
 logic [31:0] enabled;

 always_comb begin
  mapped = 1'b0;
  selected = 32'b0;
  mask = 32'b0;

  if (paddr == 32'h00000080) begin
   mapped = 1'b1;
   selected = reg_rw;
   mask = 32'hff00ffff;
  end else if (paddr == 32'h0000008c) begin
   mapped = 1'b1;
   selected = reg_w1c_a;
   mask = 32'hff00ff00;
  end else if (paddr == 32'h00000108) begin
   mapped = 1'b1;
   selected = reg_w1c_b;
   mask = 32'h00ff00ff;
  end
 end

 always_comb begin
  byte_mask[0] = {8{pstrb[0]}};
  byte_mask[1] = {8{pstrb[1]}};
  byte_mask[2] = {8{pstrb[2]}};
  byte_mask[3] = {8{pstrb[3]}};
  enabled = mask & byte_mask;
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   wait_count <= 2'b00;
   reg_rw <= 32'h10203040;
   reg_w1c_a <= 32'hff00ff00;
   reg_w1c_b <= 32'h00ff00ff;
  end else begin
   if (!psel || !penable) begin
    wait_count <= 2'b00;
   end else if (pready) begin
    wait_count <= 2'b00;
    if (pwrite) begin
     case (paddr)
      32'h00000080: reg_rw <= (reg_rw & ~enabled) | (pwdata & enabled);
      32'h0000008c: reg_w1c_a <= reg_w1c_a & ~(pwdata & enabled);
      32'h00000108: reg_w1c_b <= reg_w1c_b & ~(pwdata & enabled);
      default: begin
      end
     endcase
    end
   end else begin
    wait_count <= wait_count + 2'b01;
   end
  end
 end

 always_comb begin
  pready = !rst_n || !psel || !penable ? 1'b0 : (wait_count == 2'b10);
  prdata = 32'b0;
  pslverr = 1'b0;

  if (rst_n && psel && penable) begin
   if (mapped) begin
    pslverr = 1'b0;
    if (!pwrite) begin
     prdata = selected;
    end
   end else begin
    pslverr = 1'b1;
    prdata = 32'b0;
   end
  end
 end

endmodule

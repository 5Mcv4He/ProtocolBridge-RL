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
 logic [31:0] writable_mask;
 logic [31:0] strobe_mask;
 logic [31:0] enabled_mask;
 logic [31:0] cleared_bits;

 always_comb begin
  mapped = 1'b0;
  selected = 32'b0;
  writable_mask = 32'b0;

  unique case (paddr)
   32'h00000080: begin
    mapped = 1'b1;
    selected = reg_rw;
    writable_mask = 32'hff00ffff;
   end
   32'h0000008c: begin
    mapped = 1'b1;
    selected = reg_w1c_a;
    writable_mask = 32'hff00ff00;
   end
   32'h00000108: begin
    mapped = 1'b1;
    selected = reg_w1c_b;
    writable_mask = 32'h00ff00ff;
   end
   default: begin
    mapped = 1'b0;
    selected = 32'b0;
    writable_mask = 32'b0;
   end
  endcase
 end

 always_comb begin
  strobe_mask[7:0]   = {8{pstrb[0]}};
  strobe_mask[15:8]  = {8{pstrb[1]}};
  strobe_mask[23:16] = {8{pstrb[2]}};
  strobe_mask[31:24] = {8{pstrb[3]}};
  enabled_mask = writable_mask & strobe_mask;
  cleared_bits = pwdata & enabled_mask;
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
     unique case (paddr)
      32'h00000080: begin
       reg_rw <= (reg_rw & ~enabled_mask) |
                  (pwdata & enabled_mask);
      end
      32'h0000008c: begin
       reg_w1c_a <= reg_w1c_a & ~cleared_bits;
      end
      32'h00000108: begin
       reg_w1c_b <= reg_w1c_b & ~cleared_bits;
      end
      default: begin
      end
     endcase
    end
   end else if (wait_count < 2'd2) begin
    wait_count <= wait_count + 2'd1;
   end
  end
 end

 always_comb begin
  pready = 1'b0;
  prdata = 32'b0;
  pslverr = 1'b0;

  if (rst_n && psel && penable) begin
   pready = (wait_count == 2'd2);
   if (mapped) begin
    pslverr = 1'b0;
    if (!pwrite)
     prdata = selected;
    else
     prdata = 32'b0;
   end else begin
    pslverr = 1'b1;
    prdata = 32'b0;
   end
  end
 end

endmodule

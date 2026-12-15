module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);

 logic [1:0] wait_count;
 logic [31:0] reg_rw;
 logic [31:0] reg_w1c_a;
 logic [31:0] reg_w1c_b;
 logic [31:0] byte_mask;
 logic [31:0] enabled;
 logic mapped;
 logic [31:0] selected;

 always_comb begin
  byte_mask = { {8{pstrb[3]}}, {8{pstrb[2]}},
                {8{pstrb[1]}}, {8{pstrb[0]}} };
 end

 always_comb begin
  mapped = 1'b1;
  selected = reg_rw;
  enabled = 32'hff00ffff & byte_mask;
  if (paddr == 32'h00000080) begin
   selected = reg_rw;
   enabled = 32'hff00ffff & byte_mask;
  end else if (paddr == 32'h0000008c) begin
   selected = reg_w1c_a;
   enabled = 32'hff00ff00 & byte_mask;
  end else if (paddr == 32'h00000108) begin
   selected = reg_w1c_b;
   enabled = 32'h00ff00ff & byte_mask;
  end else begin
   mapped = 1'b0;
   selected = 32'b0;
   enabled = 32'b0;
  end
 end

 always_comb begin
  pready = 1'b0;
  prdata = 32'b0;
  pslverr = 1'b0;
  if (rst_n && psel && penable) begin
   if (wait_count == 2'b10) begin
    pready = 1'b1;
    pslverr = !mapped;
    if (mapped && !pwrite) prdata = selected;
   end
  end
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   wait_count <= 2'b00;
   reg_rw <= 32'h10203040;
   reg_w1c_a <= 32'hff00ff00;
   reg_w1c_b <= 32'h00ff00ff;
  end else if (!psel || !penable) begin
   wait_count <= 2'b00;
  end else if (pready) begin
   wait_count <= 2'b00;
   if (pwrite) begin
    if (paddr == 32'h00000080) begin
     reg_rw <= (reg_rw & ~enabled) | (pwdata & enabled);
    end else if (paddr == 32'h0000008c) begin
     reg_w1c_a <= reg_w1c_a & ~(pwdata & enabled);
    end else if (paddr == 32'h00000108) begin
     reg_w1c_b <= reg_w1c_b & ~(pwdata & enabled);
    end
   end
  end else begin
   wait_count <= wait_count + 2'b01;
  end
 end

endmodule

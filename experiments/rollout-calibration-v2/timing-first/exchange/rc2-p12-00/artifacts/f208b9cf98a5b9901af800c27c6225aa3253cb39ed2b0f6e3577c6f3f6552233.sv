module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);

 reg [31:0] r_c0;
 reg [31:0] r_c4;
 reg [31:0] r_cc;
 reg [31:0] r_10c;

 wire active;
 wire hit_c0;
 wire hit_c4;
 wire hit_cc;
 wire hit_10c;
 wire [31:0] byte_mask;
 wire [31:0] write_mask_c4;
 wire [31:0] write_mask_cc;
 wire [31:0] w1c_clear_cc;
 wire sel_c0;
 wire sel_c4;
 wire sel_cc;

 assign active = psel & penable;
 assign hit_c0  = (paddr == 32'h000000c0);
 assign hit_c4  = (paddr == 32'h000000c4);
 assign hit_cc  = (paddr == 32'h000000cc);
 assign hit_10c = (paddr == 32'h0000010c);

 assign byte_mask = {{8{pstrb[3]}}, {8{pstrb[2]}},
                     {8{pstrb[1]}}, {8{pstrb[0]}}};
 assign write_mask_c4 = byte_mask & 32'hf00ff00f;
 assign write_mask_cc = byte_mask & 32'h55aa55aa;

 assign sel_c0 = active & pwrite & hit_c0;
 assign sel_c4 = active & pwrite & hit_c4;
 assign sel_cc = active & pwrite & hit_cc;
 assign w1c_clear_cc = pwdata & write_mask_cc;

 always @* begin
  pready = 1'b0;
  pslverr = 1'b0;
  if (active) begin
   pready = 1'b1;
   pslverr = ~(hit_c0 | hit_c4 | hit_cc | hit_10c);
  end
 end

 always @* begin
  prdata = 32'h00000000;
  if (active) begin
   case (paddr)
    32'h000000c0: prdata = r_c0;
    32'h000000c4: prdata = r_c4;
    32'h000000cc: prdata = r_cc;
    32'h0000010c: prdata = r_10c;
    default:       prdata = 32'h00000000;
   endcase
  end
 end

 always @(posedge clk) begin
  if (!rst_n) begin
   r_c0 <= 32'h13572468;
   r_c4 <= 32'h24681357;
   r_cc <= 32'hffffffff;
   r_10c <= 32'h89764523;
  end
  else begin
   if (sel_c0)
    r_c0 <= (pwdata & byte_mask) | (r_c0 & ~byte_mask);

   if (sel_c4)
    r_c4 <= (pwdata & write_mask_c4) | (r_c4 & ~write_mask_c4);

   if (sel_cc)
    r_cc <= r_cc & ~w1c_clear_cc;
  end
 end

endmodule

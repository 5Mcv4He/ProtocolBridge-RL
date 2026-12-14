module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);

logic [31:0] reg20;
logic [31:0] reg2c;

logic addr20;
logic addr2c;
logic mapped;

always_comb begin
  addr20 = (paddr == 32'h00000020);
  addr2c = (paddr == 32'h0000002c);
  mapped = addr20 || addr2c;

  pready = psel && penable;
  pslverr = pready && !mapped;

  if (pready) begin
    if (addr20)
      prdata = reg20;
    else if (addr2c)
      prdata = reg2c;
    else
      prdata = 32'h00000000;
  end else begin
    prdata = 32'h00000000;
  end
end

always_ff @(posedge clk) begin
  if (!rst_n) begin
    reg20 <= 32'h12345678;
    reg2c <= 32'haabbccdd;
  end else if (pready && pwrite) begin
    if (addr20) begin
      if (pstrb[0]) reg20[7:0]   <= pwdata[7:0];
      if (pstrb[1]) reg20[15:8]  <= pwdata[15:8];
      if (pstrb[2]) reg20[23:16] <= pwdata[23:16];
      if (pstrb[3]) reg20[31:24] <= pwdata[31:24];
    end
    if (addr2c) begin
      if (pstrb[0]) reg2c[7:0]   <= pwdata[7:0];
      if (pstrb[3]) reg2c[31:24] <= pwdata[31:24];
    end
  end
end

endmodule

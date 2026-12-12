module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
logic [31:0] r40,r48,r104;
logic [1:0] cnt;
logic [1:0] sel_r;
logic [1:0] beat;

wire access = psel && penable;
wire hit40 = (paddr == 32'h00000040);
wire hit48 = (paddr == 32'h00000048);
wire hit104 = (paddr == 32'h00000104);
wire hit = hit40 || hit48 || hit104;

always_comb begin
  beat = 2'd0;
  if (hit40) beat = 2'd1;
  else if (hit48) beat = 2'd2;
  else if (hit104) beat = 2'd3;
end

always_ff @(posedge clk) begin
  if (!rst_n) begin
    r40 <= 32'h31415926;
    r48 <= 32'h99887766;
    r104 <= 32'h12348765;
    cnt <= 2'd0;
    sel_r <= 2'd0;
  end else begin
    if (!access) begin
      cnt <= 2'd0;
      sel_r <= 2'd0;
    end else begin
      if (cnt == 2'd3) begin
        cnt <= 2'd0;
        if (pwrite && hit40) begin
          if (pstrb[0]) r40[7:0]   <= pwdata[7:0];
          if (pstrb[1]) r40[15:8]  <= pwdata[15:8];
          if (pstrb[2]) r40[23:16] <= pwdata[23:16];
          if (pstrb[3]) r40[31:24] <= pwdata[31:24];
        end
      end else begin
        cnt <= cnt + 2'd1;
      end
      sel_r <= beat;
    end
  end
end

always_comb begin
  pready = 1'b0;
  pslverr = access && (cnt == 2'd3) && !hit;
  if (access && (cnt == 2'd3))
    pready = 1'b1;

  prdata = 32'd0;
  case (sel_r)
    2'd1: prdata = hit40  ? r40  : 32'd0;
    2'd2: prdata = hit48  ? r48  : 32'd0;
    2'd3: prdata = hit104 ? r104 : 32'd0;
    default: prdata = 32'd0;
  endcase
end
endmodule

module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,output logic pslverr
);
reg [1:0] cnt;
reg [31:0] r40, r48, r104;
reg w40, w48, w104;

always @(posedge clk) begin
  if (!rst_n) begin
    cnt <= 2'd0;
    r40 <= 32'h31415926;
    r48 <= 32'h99887766;
    r104 <= 32'h12348765;
    w40 <= 1'b0;
    w48 <= 1'b0;
    w104 <= 1'b0;
  end else begin
    w40 <= (paddr == 32'h00000040) && (paddr[1:0] == 2'b00);
    w48 <= (paddr == 32'h00000048);
    w104 <= (paddr == 32'h00000104);
    if (psel && penable && !pready) begin
      cnt <= cnt + 1'b1;
      if (pwrite && cnt == 2'd2) begin
        if (w40) begin
          if (pstrb[0]) r40[7:0]   <= pwdata[7:0];
          if (pstrb[1]) r40[15:8]  <= pwdata[15:8];
          if (pstrb[2]) r40[23:16] <= pwdata[23:16];
          if (pstrb[3]) r40[31:24] <= pwdata[31:24];
        end
      end
    end else begin
      cnt <= 2'd0;
    end
  end
end

always @(*) begin
  pready = psel && penable && (cnt == 2'd2);
  pslverr = 1'b0;
  prdata = 32'h0;
  if (psel && penable) begin
    if (w40) begin
      prdata = r40;
    end else if (w48) begin
      prdata = r48;
    end else if (w104) begin
      prdata = r104;
    end else begin
      prdata = 32'h0;
      pslverr = 1'b1;
    end
  end
end
endmodule

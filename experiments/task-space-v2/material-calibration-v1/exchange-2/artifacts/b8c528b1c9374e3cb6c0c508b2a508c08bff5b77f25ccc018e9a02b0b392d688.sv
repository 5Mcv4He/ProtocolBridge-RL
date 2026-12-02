module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
logic [31:0] r_w, r_w1c, r_ro;
logic [1:0] cnt;
logic active;
logic hit;
logic [31:0] mask;

assign hit = (paddr == 32'h0000000c) || (paddr == 32'h00000020) || (paddr == 32'h00000030);
assign pready = active && (cnt == 2'd1);
assign pslverr = pready && !hit;
assign prdata = hit ? (paddr == 32'h0000000c ? r_w :
                       paddr == 32'h00000020 ? r_w1c : r_ro) : 32'd0;
assign mask = (pstrb[0] ? 32'h000000ff : 32'd0) |
              (pstrb[1] ? 32'h0000ff00 : 32'd0) |
              (pstrb[2] ? 32'h00ff0000 : 32'd0) |
              (pstrb[3] ? 32'hff000000 : 32'd0);

always_ff @(posedge clk) begin
  if (!rst_n) begin
    r_w <= 32'h12345678;
    r_w1c <= 32'hffff00ff;
    r_ro <= 32'h55aa9966;
    cnt <= 2'd0;
    active <= 1'b0;
  end else begin
    if (!active) begin
      if (psel && penable) begin
        active <= 1'b1;
        cnt <= 2'd0;
      end
    end else begin
      if (cnt == 2'd1) begin
        active <= 1'b0;
        cnt <= 2'd0;
      end else begin
        cnt <= cnt + 2'd1;
      end
    end

    if (active && cnt == 2'd1) begin
      if (pwrite) begin
        if (paddr == 32'h0000000c) begin
          r_w <= (r_w & ~mask & 32'hff00ffff) | (pwdata & mask & 32'hff00ffff);
        end else if (paddr == 32'h00000020) begin
          r_w1c <= r_w1c & ~(pwdata & mask);
        end
      end
    end
  end
end
endmodule

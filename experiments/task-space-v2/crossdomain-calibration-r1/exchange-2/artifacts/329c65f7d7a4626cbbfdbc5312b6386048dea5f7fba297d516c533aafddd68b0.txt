module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
  logic [31:0] r0,r1,r2,r3;
  logic [1:0] cnt;
  logic active;
  logic [31:0] rdata;
  logic err;
  logic [31:0] wmask;
  logic [31:0] strb_mask;
  logic [31:0] wdata_masked;

  always_comb begin
    rdata = 32'd0;
    err = 1'b0;
    wmask = 32'd0;
    case (paddr)
      32'h000000c0: begin rdata = r0; wmask = 32'hffffffff; end
      32'h000000c4: begin rdata = r1; wmask = 32'hf00ff00f; end
      32'h000000cc: begin rdata = r2; wmask = 32'h55aa55aa; end
      32'h0000010c: begin rdata = r3; wmask = 32'd0; end
      default: err = 1'b1;
    endcase
    strb_mask = { {8{pstrb[3]}}, {8{pstrb[2]}}, {8{pstrb[1]}}, {8{pstrb[0]}} };
    wdata_masked = strb_mask & wmask;
  end

  // PREADY: low in reset, idle, Setup. During Access, 3 cycles low
  // (cnt 0,1,2) then high (cnt 3).
  assign pready = (psel && penable && (cnt == 2'd3));
  assign pslverr = (psel && penable && (cnt == 2'd3)) ? err : 1'b0;
  assign prdata = (psel && penable) ? rdata : 32'd0;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      r0 <= 32'h13572468;
      r1 <= 32'h24681357;
      r2 <= 32'hffffffff;
      r3 <= 32'h89764523;
      cnt <= 2'd0;
    end else begin
      if (psel && !penable) begin
        cnt <= 2'd0;
      end else if (psel && penable) begin
        if (cnt == 2'd3) begin
          cnt <= 2'd0;
          if (pwrite) begin
            case (paddr)
              32'h000000c0: r0 <= (r0 & ~wdata_masked) | (pwdata & wdata_masked);
              32'h000000c4: r1 <= (r1 & ~wdata_masked) | (pwdata & wdata_masked);
              32'h000000cc: r2 <= r2 & ~(pwdata & wdata_masked);
              default: ;
            endcase
          end
        end else begin
          cnt <= cnt + 2'd1;
        end
      end
    end
  end
endmodule

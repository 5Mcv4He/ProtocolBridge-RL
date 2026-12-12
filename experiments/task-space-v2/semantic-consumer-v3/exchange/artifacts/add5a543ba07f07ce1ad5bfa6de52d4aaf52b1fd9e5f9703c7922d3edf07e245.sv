module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
 reg [31:0] r40, r48, r104;
 reg [1:0] cnt;
 reg active;
 wire access = psel && penable;
 wire hit40 = (paddr==32'h00000040);
 wire hit48 = (paddr==32'h00000048);
 wire hit104 = (paddr==32'h00000104);
 wire mapped = hit40 || hit48 || hit104;
 wire done = active && access && (cnt==2'd3);

 assign pready = done;
 assign pslverr = done && !mapped;
 assign prdata = done ? (hit40 ? r40 : hit48 ? r48 : hit104 ? r104 : 32'h0) : 32'h0;

 always_ff @(posedge clk) begin
  if(!rst_n) begin
   r40 <= 32'h31415926;
   r48 <= 32'h99887766;
   r104 <= 32'h12348765;
   cnt <= 2'd0;
   active <= 1'b0;
  end else begin
   if(!access) begin
    cnt <= 2'd0;
    active <= 1'b0;
   end else if(!active) begin
    active <= 1'b1;
    cnt <= 2'd1;
   end else if(!done) begin
    cnt <= cnt + 2'd1;
   end else begin
    if(pwrite && hit40) begin
     r40[7:0]   <= pstrb[0] ? pwdata[7:0]   : r40[7:0];
     r40[15:8]  <= pstrb[1] ? pwdata[15:8]  : r40[15:8];
     r40[23:16] <= pstrb[2] ? pwdata[23:16] : r40[23:16];
     r40[31:24] <= pstrb[3] ? pwdata[31:24] : r40[31:24];
    end
    cnt <= 2'd0;
    active <= 1'b0;
   end
  end
 end
endmodule

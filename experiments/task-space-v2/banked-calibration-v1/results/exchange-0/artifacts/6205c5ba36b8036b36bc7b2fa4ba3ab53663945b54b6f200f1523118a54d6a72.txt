module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
logic [1:0] wait_cnt;
logic acc;
logic [31:0] r0,r1,r2,r3;
logic match;
logic [31:0] bytemask;

always_comb begin
  match=1'b0;
  if(paddr==32'h000000c0||paddr==32'h000000c4||
     paddr==32'h000000cc||paddr==32'h0000010c) match=1'b1;
end

always_comb begin
  bytemask={ {8{pstrb[3]}}, {8{pstrb[2]}}, {8{pstrb[1]}}, {8{pstrb[0]}} };
end

assign acc=psel&&penable;
assign pready=acc&&(wait_cnt==2'd2);
assign pslverr=pready&&!match;

always_comb begin
  if(paddr==32'h000000c0) prdata=r0;
  else if(paddr==32'h000000c4) prdata=r1;
  else if(paddr==32'h000000cc) prdata=r2;
  else if(paddr==32'h0000010c) prdata=r3;
  else prdata=32'b0;
end

always_ff @(posedge clk) begin
  if(!rst_n) begin
    wait_cnt<=2'd0;
    r0<=32'h13572468;
    r1<=32'h24681357;
    r2<=32'hffffffff;
    r3<=32'h89764523;
  end else begin
    if(acc && !pready) wait_cnt<=wait_cnt+2'd1;
    else wait_cnt<=2'd0;
    if(pready && match && pwrite) begin
      if(paddr==32'h000000c0) begin
        r0<=(r0&~bytemask)|(pwdata&bytemask);
      end else if(paddr==32'h000000c4) begin
        r1<=(r1&~(bytemask&32'hf00ff00f))|(pwdata&bytemask&32'hf00ff00f);
      end else if(paddr==32'h000000cc) begin
        r2<=r2&~(pwdata&bytemask&32'h55aa55aa);
      end
    end
  end
end
endmodule

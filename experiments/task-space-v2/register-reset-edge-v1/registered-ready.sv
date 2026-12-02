module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
logic [31:0] value [0:2];
integer waits;
integer target;
logic [31:0] lane_mask;
always_comb begin
 target=-1;
 if(paddr==32'h0000000c) target=0;
 if(paddr==32'h00000020) target=1;
 if(paddr==32'h00000030) target=2;
 lane_mask={{8{pstrb[3]}},{8{pstrb[2]}},{8{pstrb[1]}},{8{pstrb[0]}}};
 prdata=(target<0)?0:value[target];
 pslverr=(target<0);
 pready=(waits>=2);
end
always_ff @(posedge clk) begin
 if(!rst_n) begin
 waits<=0;
 value[0]<=32'h12345678;
 value[1]<=32'hffff00ff;
 value[2]<=32'h55aa9966;
 end else begin
 if(!psel || !penable || pready) waits<=0;else waits<=waits+1;
 if(psel && penable && pready && pwrite) begin
 case(target)
 0:begin
 for(integer bitnum=0;bitnum<32;bitnum=bitnum+1)
 if((pstrb[bitnum/8]) && ((32'hff00ffff >> bitnum) & 1))
 value[0][bitnum]<=pwdata[bitnum];
 end
 1:begin
 for(integer bitnum=0;bitnum<32;bitnum=bitnum+1)
 if((pstrb[bitnum/8]) && ((32'hffffffff >> bitnum) & 1))
 value[1][bitnum]<=value[1][bitnum] & ~pwdata[bitnum];
 end
 default:begin end
 endcase
 end
 end
end
endmodule

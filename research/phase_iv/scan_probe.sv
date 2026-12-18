module scan_probe(input wire clk, nreset, mode, di, dout, clk2, rst2, mode2, di2, do2);
 integer count = 0;
 always @(posedge clk) begin
   if (count < 100000) $display("SCAN %0d %b",count,{nreset,mode,di,dout,clk2,rst2,mode2,di2,do2});
   count=count+1;
 end
 final $display("SCAN_TOTAL %0d",count);
endmodule
bind test_top scan_probe scan_p(
 cjtag_if_port.tckc,cjtag_if_port.ntrst,cjtag_if_port.tmsc,cjtag_if_port.tdic,cjtag_if_port.tdoc,
 cjtag_ctrl_if_port.tckc,cjtag_ctrl_if_port.ntrst,cjtag_ctrl_if_port.tmsc,cjtag_ctrl_if_port.tdic,cjtag_ctrl_if_port.tdoc);

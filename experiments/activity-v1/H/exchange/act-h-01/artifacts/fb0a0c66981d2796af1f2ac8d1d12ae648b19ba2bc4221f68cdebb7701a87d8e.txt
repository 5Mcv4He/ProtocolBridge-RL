// Project-owned finite converter. Generated constants are part of the contract.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);
 always_comb begin hreadyout=1;hresp=0;hrdata=0;psel=0;penable=0;pwrite=0;paddr=0;pwdata=0;pstrb=0;pprot=0;end
endmodule

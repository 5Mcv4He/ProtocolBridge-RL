module pixels(input wire clk, dclk, input wire [4:0] hctl,dctl, input wire [31:0] hdata,ddata);
integer n=0;
always @(posedge clk) begin
 if(n<200000) $display("DOT %0d %b %b %b %h %h",n,dclk,hctl,dctl,hdata,ddata);
 n=n+1;
end
final $display("DOTS %0d",n);
endmodule
bind test_top pixels v(
 host_if.PixelClock,device_if.PixelClock,
 {host_if.Vsync,host_if.Hsync,host_if.DataEnable,host_if.ShutDown,host_if.ColorMode},
 {device_if.Vsync,device_if.Hsync,device_if.DataEnable,device_if.ShutDown,device_if.ColorMode},
 host_if.PixelData,device_if.PixelData);

module pb4_capture(input c,ws,a,b,c2,ws2,d,e);
integer i=0;
always @(posedge c) begin
 if(i<30000) $display("AUD %0d %b%b%b%b%b%b%b",i,ws,a,b,c2,ws2,d,e);
 i=i+1;
end
final $display("AUDIO_CYCLES %0d",i);
endmodule
bind test_top pb4_capture pb_audio(i2s_dut_env1_if.sck,i2s_dut_env1_if.ws,i2s_dut_env1_if.tx_sd,i2s_dut_env1_if.rx_sd,i2s_dut_env2_if.sck,i2s_dut_env2_if.ws,i2s_dut_env2_if.tx_sd,i2s_dut_env2_if.rx_sd);

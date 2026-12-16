`timescale 1ns/1ps
// Synthetic 003 trace. Hold offers until handshake. Vary idle bus inputs.
module tb;
  bit clk,rst_n;
  bit [31:0] s_awaddr,s_wdata,s_araddr,prdata;
  bit [3:0] s_wstrb;
  bit s_awvalid,s_wvalid,s_arvalid,s_bready,s_rready,pready,pslverr;
  wire s_awready,s_wready,s_arready,s_bvalid,s_rvalid,psel,penable,pwrite;
  wire [31:0] paddr,pwdata,s_rdata;
  wire [3:0] pstrb;
  wire [2:0] pprot;
  wire [1:0] s_bresp,s_rresp;
  bridge dut(.*);
  always #5 clk=!clk;
  integer t,epoch,age,a,w,r;
  integer variant;
  bit take_a,take_w,take_r;
  initial begin
    if (!$value$plusargs("variant=%d",variant)) $fatal;
    for(t=0;t<1104;t=t+1)begin
      epoch=t/184; age=t%184;
      rst_n=(age>=3);
      if(!rst_n) begin
        a=0;w=0;r=0;
        s_awvalid=0;s_wvalid=0;s_arvalid=0;
      end else begin
        if(take_a)begin a=a+1;s_awvalid=0;end
        if(take_w)begin w=w+1;s_wvalid=0;end
        if(take_r)begin r=r+1;s_arvalid=0;end
        if(variant>=8 && epoch<3 && age<68)begin
          // Force isolated reads. The first successor arrives before selection,
          // during the first response stall, or on its retirement edge.
          if (age==3 || (epoch==0 && age==4) || (epoch==1 && age==(variant==9 ? 4 : 22))
              || (epoch==2 && age==37)) s_arvalid=1;
        end else if(age<130)begin
          if(epoch!=1 || age>31)s_awvalid=1;
          if(epoch!=2 || age>35)s_wvalid=1;
          if(epoch!=1 || age>22)s_arvalid=1;
        end
        // Enter the next reset with, respectively, a pending read, two
        // address halves, stalled Access, an unretired write, and Setup.
        if(epoch==0 && age==164)s_arvalid=1;
        if(epoch==1 && age>=167 && age<=168)s_awvalid=1;
        if(epoch==2 && age==173)begin s_awvalid=1;s_wvalid=1;end
        if(epoch==3 && age==166)begin s_awvalid=1;s_wvalid=1;end
        if(epoch==4 && age==182)s_arvalid=1;
      end
      s_awaddr=s_awvalid ? 32'h88000000+epoch*4096+a*4 : 32'hf0000000+t*4;
      s_araddr=s_arvalid ? 32'h11000000+epoch*4096+r*4 : 32'he0000000+t*4;
      s_wdata=s_wvalid ? (32'h51bd3764 ^ w*32'h012457ab ^ variant) : ~t;
      s_wstrb=s_wvalid ? w*5+variant : ~t;
      s_bready=((age>42 && (t+variant)%7>1)||age>130) && !(epoch==3 && age>=163);
      s_rready=((age>36 && (t+variant)%5>1)||age>130) && !(epoch==0 && age>=162);
      if(variant>=8 && epoch<3 && age<68) s_rready=(age>=37);
      pready=(age>130 || (age+variant)%6>=3) && !(epoch==2 && age>=171);
      prdata=32'h73487023 ^ (t*32'h02012454) ^ variant;
      pslverr=((t+variant)%7<3);
      @(posedge clk);
      take_a=s_awvalid&&s_awready;
      take_w=s_wvalid&&s_wready;
      take_r=s_arvalid&&s_arready;
      $display("Q %d %b %b %b %h %b %b %h %h %b %b %h %b %b %b %b %b %h %b %b %b %b %h %h %h %h %b %h %b",
               t,rst_n,s_awvalid,s_awready,s_awaddr,s_wvalid,s_wready,s_wdata,s_wstrb,
               s_arvalid,s_arready,s_araddr,s_bvalid,s_bready,s_bresp,s_rvalid,s_rready,s_rdata,s_rresp,
               psel,penable,pwrite,paddr,pwdata,pstrb,pprot,pready,prdata,pslverr);
      @(negedge clk);
    end
    $display("COMPLETE");$finish;
  end
endmodule

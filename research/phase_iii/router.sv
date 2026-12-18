 // A data-only request cannot survive reset and pair with a fresh address.
 i=0;
 s_wdata=32'h31298ff5;s_wstrb=4'b0011;s_wvalid=1;
 for(t=0;t<16;t=t+1) begin
  #4;
  if({psel,penable,s_bvalid,s_rvalid}!==0)
    mismatch("data_only",0,{psel,penable,s_bvalid,s_rvalid});
  w=s_wvalid && s_wready===1'b1;
  clk=1;#4;clk=0;
  if(w) s_wvalid=0;
 end
 if(s_wvalid) mismatch("w_wait",1,0);
 rst_n=0;
 #4;clk=1;#4;clk=0;
 rst_n=1;
 s_wdata=~s_wdata;s_wstrb=~s_wstrb;
 s_awaddr=BASE_ADDR;s_awvalid=1;
 for(t=0;t<36;t=t+1) begin
  #4;
  if({psel,penable,s_bvalid,s_rvalid}!==0)
    mismatch("cancelled_w",0,{psel,penable,s_bvalid,s_rvalid});
  aw=s_awvalid && s_awready===1'b1;
  clk=1;#4;clk=0;
  if(aw) s_awvalid=0;
  if(t==15 && s_awvalid) mismatch("aw_wait",1,0);
 end
 rst_n=0;
 #4;clk=1;#4;clk=0;
 rst_n=1;

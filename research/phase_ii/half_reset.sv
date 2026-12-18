 // Offer just AW. Sample READY before the accepting edge.
 i=0;
 s_awaddr=FIRST_MAPPED;
 s_awvalid=1;
 for(t=0;t<16;t=t+1) begin
  #4;
  if({psel,penable,s_bvalid,s_rvalid}!==0)
    mismatch("address_only",0,{psel,penable,s_bvalid,s_rvalid});
  aw=s_awvalid && s_awready===1'b1;
  clk=1;#4;clk=0;
  if(aw) s_awvalid=0;
 end
 if(s_awvalid) mismatch("aw_wait",1,0);
 rst_n=0;
 #4;clk=1;#4;clk=0;
 rst_n=1;
 s_awaddr=s_awaddr^32'h80000000;
 s_wvalid=1;s_wdata=32'h7abef501;s_wstrb=4'b1010;
 // The cancelled address must not pair with data from the new epoch.
 for(t=0;t<36;t=t+1) begin
  #4;
  if({psel,penable,s_bvalid,s_rvalid}!==0)
    mismatch("cancelled_aw",0,{psel,penable,s_bvalid,s_rvalid});
  w=s_wvalid && s_wready===1'b1;
  clk=1;#4;clk=0;
  if(w) s_wvalid=0;
  if(t==15 && s_wvalid) mismatch("w_wait",1,0);
 end
 rst_n=0;
 #4;clk=1;#4;clk=0;
 rst_n=1;

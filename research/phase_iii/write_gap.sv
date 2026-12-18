// Isolate the request side by cancelling before any APB completion.
task edge_tick;
 begin clk=1;#4;clk=0; end
endtask
task wait_for_half(input integer aw_first);
 begin
  s_awvalid=aw_first;
  s_wvalid=!aw_first;
  for(t=0;t<16;t=t+1) begin
   #4;
   if({psel,penable,s_bvalid,s_rvalid}!==0) mismatch("early",0,1);
   if((aw_first ? s_awready : s_wready)===1'b1) begin
    edge_tick();
    if(aw_first) begin s_awvalid=0;s_awaddr=~s_awaddr; end
    else begin s_wvalid=0;s_wdata=~s_wdata;s_wstrb=~s_wstrb; end
    disable wait_for_half;
   end
   edge_tick();
  end
  if(aw_first) mismatch("aw_wait",1,0);
  else mismatch("w_wait",1,0);
 end
endtask
initial begin
 rst_n=0;s_bready=0;s_rready=0;s_awvalid=0;s_wvalid=0;s_arvalid=0;
 pready=0;pslverr=0;prdata=0;s_awaddr=0;s_araddr=0;s_wdata=0;s_wstrb=0;
 repeat(3) begin #4;edge_tick();end
 for(i=0;i<N;i=i+1) begin
  s_awaddr=BASE_ADDR;s_wdata=32'h41acb775;s_wstrb=4'b0101;rst_n=1;
  wait_for_half(ADDRESS_FIRST);
  // No second VALID. This time must not be charged against either 16-cycle bound.
  repeat(i==0 ? 0 : i==1 ? 16 : 37) begin
   #4;
   if({psel,penable,s_bvalid,s_rvalid}!==0) mismatch("unpaired",0,1);
   edge_tick();
  end
  wait_for_half(!ADDRESS_FIRST);
  begin: setup
   for(t=0;t<16;t=t+1) begin
    #4;
    if({s_bvalid,s_rvalid,penable}!==0) mismatch("premature",0,1);
    if(psel===3'b001) begin
     if({pwrite,paddr,pwdata,pstrb}!=={1'b1,32'b0,32'h41acb775,4'b0101})
       mismatch("capture",1,0);
     edge_tick();
     disable setup;
    end
    if(psel!==0) mismatch("target",1,psel);
    edge_tick();
   end
   mismatch("no_setup",1,0);
  end
  rst_n=0;#4;edge_tick();
 end
 $display("COMPLETE %0d",N);
 $finish;
end
endmodule

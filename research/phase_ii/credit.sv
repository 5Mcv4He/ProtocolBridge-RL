`timescale 1ns/1ps
module monitor;
localparam integer WC=WRITE_DEPTH, RC=READ_DEPTH;
logic clk=0,rst_n,s_awvalid,s_wvalid,s_arvalid,s_bready,s_rready,pready,pslverr;
logic [31:0] s_awaddr,s_wdata,s_araddr,prdata;
logic [3:0] s_wstrb;
wire s_awready,s_wready,s_arready,s_bvalid,s_rvalid,psel,penable,pwrite;
wire [31:0] s_rdata,paddr,pwdata;
wire [1:0] s_bresp,s_rresp;
wire [3:0] pstrb;
wire [2:0] pprot;
bridge dut(.*);
integer i,cycle,epoch,aw,w,ar,b,r,state,age,preference,wr,err;
integer responses=0,waited=0,full=0,held_b=0,held_r=0,aborts=0;
reg pending;
task mismatch(input string key,input [31:0] want,input [31:0] got);
  begin $display("DIFF %0d %s %h %h",i,key,want,got); $finish; end
endtask
function automatic [31:0] payload(input integer index);
  payload=32'hface1120+index;
endfunction
initial begin
 for(i=0;i<4040;i=i+1) begin
  // Cancel pending write and read responses before the four draining epochs.
  epoch=i<40 ? i/20 : (i-40)/1000;
  cycle=i<40 ? i%20 : (i-40)%1000;
  rst_n=cycle>=2;
  if(!rst_n) begin
    if(i>0 && cycle==0 && state==3 && pending) aborts=aborts+1;
    aw=0; w=0; ar=0; b=0; r=0;
    state=0; preference=0; wr=0; age=0; pending=0;
  end
  s_awvalid=rst_n && aw<18 && (epoch!=1 || cycle>=11);
  s_wvalid=rst_n && w<18 && (epoch!=2 || cycle>=15);
  s_arvalid=rst_n && ar<18 && (epoch!=0 || cycle>=10);
  s_awaddr=aw*4; s_wdata=payload(w); s_wstrb=w;
  s_araddr=32'h400+ar*4;
  s_bready=cycle>=45 && cycle%7==0;
  s_rready=cycle>=35 && cycle%5==0;
  pready=(cycle%4==0);
  pslverr=((r+b)%5==1);
  prdata=32'h91000000+r;
  #4;
  if(rst_n) begin
    if(psel!==(state==1 || state==2)) mismatch("select",state==1 || state==2,psel);
    if(penable!==(state==2)) mismatch("enable",state==2,penable);
    if(state!=3 && {s_bvalid,s_rvalid}!==0) mismatch("early",0,{s_bvalid,s_rvalid});
    case(state)
      0: begin
        if((aw>b && w>b) || ar>r) begin
          wr=(ar==r || ((aw>b && w>b) && preference));
          preference=!wr;
          state=1;
        end
      end
      1,2: begin
        if(pwrite!==wr[0]) mismatch("direction",wr,pwrite);
        if(paddr!==(wr ? 4*b : 32'h400+4*r)) mismatch("address",wr ? 4*b : 32'h400+4*r,paddr);
        if(pprot!==0) mismatch("protection",0,pprot);
        if(pstrb!==(wr ? b[3:0] : 4'd0)) mismatch("lanes",wr ? b[3:0] : 4'd0,pstrb);
        if(wr && pwdata!==payload(b)) mismatch("payload",payload(b),pwdata);
        if(state==1) state=2;
        else if(pready) begin state=3; age=0; pending=0; err=pslverr; end
        else waited=waited+1;
      end
      3: begin
        age=age+1;
        if((wr ? s_rvalid : s_bvalid)!==0) mismatch("owner",0,wr ? s_rvalid : s_bvalid);
        if((wr ? s_bvalid : s_rvalid)===1) begin
          pending=1;
          if((wr ? s_bresp : s_rresp)!==(err ? 2'd2 : 2'd0))
            mismatch("error",err ? 2 : 0,wr ? s_bresp : s_rresp);
          if(!wr && s_rdata!==32'h91000000+r) mismatch("read",32'h91000000+r,s_rdata);
          if(wr ? s_bready : s_rready) begin
            if(wr) b=b+1; else r=r+1;
            state=0; pending=0; responses=responses+1;
          end else if(wr) held_b=held_b+1;
          else held_r=held_r+1;
        end else if(pending || age>=16) mismatch("missing",1,0);
      end
    endcase
    // The response handshake at this edge can fund a simultaneous acceptance.
    if(s_awvalid && s_awready) aw=aw+1;
    if(s_wvalid && s_wready) w=w+1;
    if(s_arvalid && s_arready) ar=ar+1;
    if(aw-b>WC) mismatch("aw_credits",WC,aw-b);
    if(w-b>WC) mismatch("w_credits",WC,w-b);
    if(ar-r>RC) mismatch("ar_credits",RC,ar-r);
    if(aw-b==WC && ar-r==RC && w-b==WC) full=full+1;
    if(cycle==999 && r+b!=36) mismatch("drain",36,r+b);
  end
  #1; clk=1; #5; clk=0;
 end
 if(responses==144 && full>0 && waited>0 && held_b>0 && held_r>0 && aborts==2) $display("COMPLETE 4040");
 $finish;
end
endmodule

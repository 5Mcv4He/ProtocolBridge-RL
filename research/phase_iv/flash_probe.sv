// Measure the data on release, but qualify the transfer at strobe assertion.
// "accept" is a local observation, independent of any transaction summary.
module flash_probe(input wire ce_n, wr_n, rd_n, cle, ale, input wire [7:0] data);
 integer n=0;
 reg active=0;
 reg [15:0] acc=16'h4f4e;
 integer j;
 reg [7:0] item, low;
 always @(negedge rd_n) active = !ce_n;
 always @(posedge wr_n) if (!ce_n) $display("LATCH %b%b %h",cle,ale,data);
 always @(posedge rd_n) if (active) begin
  $display("OCTET %0d %b %h",n,ce_n,data);
  if(n>=4) begin
   item=data;
   if(n<258) begin
    for(j=7;j>=0;j=j-1)
     acc=(acc<<1)^((acc[15]^item[j]) ? 16'h8005 : 16'h0);
   end else if(n==258) low=item;
   else $display("PAGE_END %h %h %b",acc,{item,low},acc=={item,low});
  end
  n=n+1;
 end
 final $display("OCTETS %0d",n);
endmodule

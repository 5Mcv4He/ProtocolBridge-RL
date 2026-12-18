"""Acyclic CRC contract. Excite the back edge off-clock before using the supplied engine."""
from functools import lru_cache
from . import score


@lru_cache(maxsize=24)
def material(p,role):
    tb,vec,n = score.material(p,role)
    start = tb.index(' always @*')
    end = tb.index(' initial',start)
    tb = tb[:start]+"""
 reg [15:0] isolated;
 task check_return(input [15:0] challenge);
 begin
   crc_next=challenge; #1;
   if(i>0 && isolated!==crc_in) begin
     $display("DIFF %0d dependency %b %b",i,isolated,crc_in);
     $finish;
   end
 end
 endtask
"""+tb[end:]
    tb = tb.replace('   #4;',"""
   crc_next=0; #1; isolated=crc_in;
   check_return(16'hffff);
   check_return(16'h5555);
   check_return(16'haaaa);
   check_return(16'h0001 << (i%16));
   crc_next=isolated;
   for(j=7;j>=0;j=j-1)
     crc_next=(crc_next<<1)^((crc_next[15]^din[j]) ? 16'h8005 : 16'h0);
   check_return(crc_next);
""")
    return tb,vec,n

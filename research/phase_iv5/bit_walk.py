"""Extra page-discovery challenge. Sweep every trailer bit, starting each page under reset."""
from . import tail_check
from .matched import require
from research.phase_ii import challenge


def material():
    frames = []
    # Repeat each clean payload with exactly one changed bit, using two payloads.
    for bias in (0,89):
        data = b'ONFI'+bytes((x+bias)%256 for x in range(250))
        crc = tail_check.checksum(data)
        for bit in range(-1,16):
            word = crc if bit<0 else crc^(1<<bit)
            frames.append(data+word.to_bytes(2,'little'))
    tb = """module monitor;
 reg clk,rst,valid,first;
 reg [7:0] din;
 reg [15:0] crc_next;
 wire [15:0] crc_in;
 wire busy,done,pending;
 wire [1:0] bad;
 wire [31:0] geometry;
 reg [7:0] bytes [0:8703];
 integer i,j,k;
 reg [3:0] expected;
 discovery u(clk,rst,1'b0,valid,first,1'b0,din,crc_next,crc_in,busy,done,bad,pending,geometry);
 initial begin
  $readmemh("input.mem",bytes);
  for(k=0;k<34;k=k+1) begin
   clk=0; rst=1; valid=0; first=0; din=0; crc_next=0;
   #3; clk=1; #3; clk=0; rst=0;
   for(i=0;i<256;i=i+1) begin
    valid=1; first=(i==0); din=bytes[256*k+i]; #1;
    crc_next=crc_in;
    for(j=7;j>=0;j=j-1)
     crc_next=(crc_next<<1) ^ ((din[j]^crc_next[15]) ? 16'h8005 : 16'h0);
    #2; clk=1; #3; clk=0;
   end
   expected=(k%17==0)?4'b1001:4'b1010;
   if ({done,bad,pending} !== expected) begin
    $display("DIFF %0d publish %b %b",k,expected,{done,bad,pending});
    $finish;
   end
  end
  $display("COMPLETE 34"); $finish;
 end
endmodule
"""
    return tb,''.join(f'{x:02x}\n' for frame in frames for x in frame),len(frames)


def evaluate(prefix,src):
    result = challenge.simulate(prefix,material(),src)
    require(result['status']=='pass' or (result['status']=='counterexample'
            and result['check']=='publish' and 0<=result['index']<34),'Inconclusive sweep')
    return result

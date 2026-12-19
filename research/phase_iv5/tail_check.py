"""Independent discovery-page end check. Only self-generated, public examples."""
from research.phase_ii import challenge


def checksum(data):
    value = 0x4f4e
    for byte in data:
        value ^= byte << 8
        for _ in range(8):
            value = ((value << 1) ^ (0x8005 if value & 0x8000 else 0)) & 0xffff
    return value


def probe(flip):
    # Fresh reset. No stall, abort, pending page or concurrent ack.
    body = b'ONFI' + bytes(range(250))
    tail = checksum(body) ^ flip
    raw = body + tail.to_bytes(2,'little')
    bench = """module monitor;
 reg clk,rst,valid,first;
 reg [7:0] din;
 reg [15:0] crc_next;
 wire [15:0] crc_in;
 wire busy,done,pending;
 wire [1:0] bad;
 wire [31:0] geometry;
 reg [7:0] bytes [0:255];
 integer i,j;
 discovery u(clk,rst,1'b0,valid,first,1'b0,din,crc_next,crc_in,busy,done,bad,pending,geometry);
 initial begin
  $readmemh("input.mem", bytes);
  clk=0; rst=1; valid=0; first=0; din=0; crc_next=0;
  #3; clk=1; #3; clk=0; rst=0;
  for(i=0;i<256;i=i+1) begin
   valid=1; first=(i==0); din=bytes[i]; #1;
   crc_next=crc_in;
   for(j=7;j>=0;j=j-1)
    crc_next=(crc_next<<1) ^ ((din[j]^crc_next[15]) ? 16'h8005 : 16'h0);
   #2; clk=1; #3; clk=0;
  end
  if ({done,bad,pending} !== 4'bEXPECTED)
   $display("DIFF 255 publish EXPECTED %b",{done,bad,pending});
  else $display("COMPLETE 256");
  $finish;
 end
endmodule
"""
    return (bench.replace('EXPECTED','1010' if flip else '1001'),
            ''.join(f'{b:02x}\n' for b in raw),256)


def evaluate(prefix, src):
    return [challenge.simulate(prefix,probe(mask),src) for mask in (0,1,256)]

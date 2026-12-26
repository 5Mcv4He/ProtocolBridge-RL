"""Source-isolated synchronous systems. One clock, active-high synchronous reset.
A sequence starts with reset. A 16-bit stimulus bus packs all controls and
operands. Observe outputs after each rising edge. All input patterns are legal.
Each Python transition function is independent of the Verilog implementation.
"""
from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class Core:
    name: str
    spec: str
    body: str
    oracle: object
    faults: tuple

    def rtl(self, indices=()):
        text = self.body
        for i in indices:
            old,new = self.faults[i]
            if text.count(old)!=1:
                raise ValueError(old)
            text = text.replace(old,new)
        return ('module target(input wire clk,rst,input wire [15:0] d,output wire [15:0] y);\n'
                +text.strip()+'\nendmodule\n')


def meter(seq):
    reading = 0
    for reset,d in seq:
        if reset or d&0x8000:
            reading = 0
        elif d&0x4000:
            if d&0x2000:
                reading = d & 4095
            elif not d&0x1000:
                delta = int.from_bytes((d&255).to_bytes(1,'little'),'little',signed=True)
                reading = min(4095,max(0,reading+delta))
        yield reading


METER=Core('trim','Clear has priority. On enable, calibration loads a 12-bit value even while frozen. '
    'Otherwise add signed 8-bit deltas unless frozen. Saturate at 0 and 4095.',"""
reg [11:0] count;
wire clear=d[15], enable=d[14], calibrate=d[13], freeze=d[12];
wire signed [13:0] delta={{6{d[7]}},d[7:0]};
wire signed [13:0] total=$signed({2'b0,count})+delta;
always @(posedge clk) begin
 if (rst || clear) count<=0;
 else if (enable) begin
  if (calibrate) count<=d[11:0];
  else if (!freeze) count<=total[13] ? 0 : total[12] ? 4095 : total[11:0];
 end
end
assign y={4'd0,count};
""",meter,(('enable) begin','enable && !freeze) begin'),("{{6{d[7]}},d[7:0]}","{6'b0,d[7:0]}")))


def quadrature(seq):
    ring = (0,1,3,2)
    count = last = 0
    for reset,d in seq:
        bad = 0
        if reset:
            count = last = 0
        elif d&4:
            now = ring.index(d&3)
            step = (now-last)%4
            last = now
            bad = int(step==2)
            if d&8:
                count = (d>>4)&255
            else:
                count = (count+(0,1,0,-1)[step])%256
        yield bad*256+count


QUAD=Core('encoder','Sample enabled Gray encoder positions 00,01,11,10. '
    'Add or subtract one for neighbors. An opposite position flags one invalid pulse. '
    'Always resynchronize on a sample. Index presets the count and preserves error detection.',"""
reg [7:0] pos;
reg [1:0] prev;
reg fault;
wire tick=d[2], mark=d[3];
wire [1:0] change=prev^d[1:0];
wire forward=prev[1]^d[0];
always @(posedge clk) begin
 fault<=0;
 if (rst) begin prev<=0; pos<=0; end
 else if (tick) begin
  prev<=d[1:0];
  fault<= &change;
  if (mark) pos<=d[11:4];
  else if (^change) pos<=forward ? pos+1 : pos-1;
 end
end
assign y={7'd0,fault,pos};
""",quadrature,(('if (mark)','if (mark && !(&change))'),('prev[1]^d[0]','prev[0]^d[1]')))


def rate(seq):
    phase = active = pending = 0
    for reset,d in seq:
        pulse = 0
        if reset:
            phase = active = pending = 0
        else:
            old = pending
            if d&1024:
                pending = d&255
            if d&512:
                phase = 0
                active = old
            elif d&256:
                pulse,phase = divmod(phase+active,256)
                if pulse:
                    active = old
        yield active*256+phase


RATE=Core('divider','Fractional baud generator. Sample a shadow divisor on write. Restart clears phase. '
    'An enabled tick advances modulo 256. Only restart or wrap transfers the pre-edge shadow to active.',"""
reg [7:0] acc,inc,shadow;
wire program_we=d[10],restart=d[9],step=d[8];
wire [8:0] sum={1'b0,acc}+inc;
always @(posedge clk)
 if (rst) begin acc<=0; inc<=0; shadow<=0; end
 else begin
  if (program_we) shadow<=d[7:0];
  if (restart) acc<=0;
  else if (step) acc<=sum[7:0];
  if (restart || (step && sum[8])) inc<=shadow;
 end
assign y={inc,acc};
""",rate,(('inc<=shadow','inc<=program_we ? d[7:0] : shadow'),('step && sum[8]','sum[8]')))


def rows(seq):
    banks = {}
    for reset,d in seq:
        bank = d>>8&1
        row = d&255
        hit = 0
        if reset or d&4096:
            banks.clear()
        elif d&2048:
            banks.pop(bank,None)
        elif d&1024:
            hit = int(banks.get(bank)==row)
            if d&512:
                banks.pop(bank,None)
            else:
                banks[bank]=row
        yield hit*1024+sum(1<<(8+k) for k in banks)+banks.get(bank,0)


ROWS=Core('row_cache','Two independent open-row tags. Refresh closes both. Precharge closes selected '
    'bank before request. An access tests the previous tag and optionally auto-closes. '
    'Report hit, both valid flags and selected row (zero if invalid).',"""
reg [7:0] tag[0:1];
reg [1:0] opened;
reg hit;
wire refresh=d[12], close_one=d[11], req=d[10],auto_close=d[9],bank=d[8];
always @(posedge clk) begin
 hit<=0;
 if (rst || refresh) opened<=0;
 else if (close_one) opened[bank]<=0;
 else if (req) begin
  hit<=opened[bank] && tag[bank]==d[7:0];
  tag[bank]<=d[7:0];
  opened[bank]<=!auto_close;
 end
end
assign y={5'd0,hit,opened,opened[bank]?tag[bank]:8'd0};
""",rows,(('if (close_one)','if (close_one && !req)'),('opened[bank]<=!auto_close','opened[bank]<=1')))


def alarm(seq):
    pending=set()
    for reset,d in seq:
        if reset:
            pending.clear()
        else:
            masked = bool(d&4096)
            for i in range(6):
                if d>>(i+6)&1:
                    pending.discard(i)
                if d>>i&1 and not masked:
                    pending.add(i)
        code = min(pending)+1 if pending else 0
        yield code*256+sum(2**i for i in pending)


ALARM=Core('irq','Latch six interrupt sources. Acknowledge specific bits. '
    'New arrivals win ties. Mask suppresses new arrivals only. Report pending and smallest 1-based source.',"""
reg [5:0] req;
wire mask=d[12];
wire [5:0] events=mask ? 0 : d[5:0];
wire [5:0] ack=d[11:6];
always @(posedge clk)
 if (rst) req<=0;
 else req<=(req & ~ack) | events;
wire [2:0] code=req[0]?1:req[1]?2:req[2]?3:req[3]?4:req[4]?5:req[5]?6:0;
assign y={5'd0,code,2'b0,req};
""",alarm,(('(req & ~ack) | events','(req | events) & ~ack'),('else req<=','else if (!mask) req<=')))


def deserializer(seq):
    shift = []
    value = 0
    for reset,d in seq:
        fresh=0
        if reset:
            shift=[]
            value=0
        elif d&4:
            shift=[]
        elif d&2:
            shift.append(d%2)
            if len(shift)==8:
                value=sum(b<<(7-i) for i,b in enumerate(shift))
                fresh=1
                shift=[]
        yield value+fresh*256+len(shift)*512


SERIAL=Core('receiver','MSB-first gated bit receiver. Cancel discards only the partial word. '
    'Retain last completed byte. Pulse fresh on the eighth accepted bit. Report bit count as well.',"""
reg [2:0] index;
reg [7:0] bits,byte_q;
reg fresh;
wire cancel=d[2],enable=d[1];
always @(posedge clk) begin
 fresh<=0;
 if (rst) begin index<=0; bits<=0; byte_q<=0; end
 else if (cancel) index<=0;
 else if (enable) begin
  bits<={bits[6:0],d[0]};
  index<=index+1;
  if (index==7) begin byte_q<={bits[6:0],d[0]}; fresh<=1; end
 end
end
assign y={4'd0,index,fresh,byte_q};
""",deserializer,(('if (cancel)','if (cancel && !enable)'),('byte_q<={bits[6:0],d[0]}','byte_q<=bits')))
CORES=(METER,QUAD,RATE,ROWS,ALARM,SERIAL)


def stimuli(seed, n=128):
    rnd=Random(seed)
    for i in range(n):
        yield 1, rnd.randrange(65536)
        for j in range(32):
            word=rnd.randrange(65536)
            if i%3==0:
                word=(word&~(0x8000|4096|4))|2
            if i%5==1:
                word &= ~512
            yield 0,word

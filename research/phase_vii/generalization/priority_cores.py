"""Six stateful design contexts. The only trained subproblem is competing updates."""
from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class Circuit:
    name: str
    function: str
    field: tuple
    body: str
    model: object

    def rtl(self,line):
        return """module target(input wire clk,rst,input wire [15:0] d,output wire [15:0] y);
"""+self.body.strip().replace('/*UPDATE*/',line)+'\nendmodule\n'


def dma(seq,first):
    remaining=descriptor=0
    for rst,d in seq:
        if rst:
            remaining=descriptor=0
        else:
            load=bool(d&256)
            tick=bool(d&512) and bool(d&1024) and remaining!=0
            if load and (first or not tick):
                remaining=descriptor
            elif tick:
                remaining-=1
            if d&2048:
                descriptor=d%256
        yield (descriptor<<8)+remaining


DMA=Circuit('dma','DMA rearm versus final-beat accounting. A descriptor write affects future cycles.',
 ('new_left','left_q','rearm','desc','beat','dec_left'),"""
reg [7:0] left_q,desc;
wire rearm=d[8],beat=d[9] && d[10] && left_q!=0;
wire [7:0] dec_left=left_q-1;
wire [7:0] new_left;
/*UPDATE*/
always @(posedge clk)
 if (rst) begin desc<=0; left_q<=0; end
 else begin
  if (d[11]) desc<=d[7:0];
  left_q<=new_left;
 end
assign y={desc,left_q};
""",dma)


def collect(seq,first):
    sampled=active=0
    for rst,d in seq:
        if rst:
            sampled=active=0
        else:
            push=bool(d&256) and not d&512
            pop=bool(d&1024)
            if pop and (first or not push):
                active=0
            elif push:
                active=1
            if push:
                sampled=d%256
        yield (active<<8)+(sampled if active else 0)


MAIL=Circuit('mail','Sensor mailbox with rejected corrupt samples and concurrent host acknowledge.',
 ('valid_d','valid_q','ack','0','capture','1'),"""
reg [7:0] value;
reg valid_q;
wire ack=d[10],capture=d[8] && !d[9];
wire valid_d;
/*UPDATE*/
always @(posedge clk)
 if (rst) begin value<=0; valid_q<=0; end
 else begin
  if (capture) value<=d[7:0];
  valid_q<=valid_d;
 end
assign y={7'd0,valid_q,valid_q ? value : 8'd0};
""",collect)


def lock(seq,first):
    owner=0
    for rst,d in seq:
        if rst:
            owner=0
        elif owner==0 or d&4:
            candidates=[i for i in (1,2) if d&i]
            if candidates:
                owner=min(candidates) if first else max(candidates)
        yield owner


LOCK=Circuit('lock','Non-preemptive grant. Release opens a re-arbitration window but holds owner without requests.',
 ('grant_d','grant_q','request_p','1','request_q','2'),"""
reg [1:0] grant_q;
wire open=grant_q==0 || d[2];
wire request_p=open && d[0],request_q=open && d[1];
wire [1:0] grant_d;
/*UPDATE*/
always @(posedge clk) grant_q<=rst ? 0 : grant_d;
assign y={14'd0,grant_q};
""",lock)


def adc(seq,first):
    lo=hi=0
    for rst,d in seq:
        if rst:
            lo=hi=0
        else:
            low,high=d%16,d//16%16
            if d&256 and (first or not d&512):
                lo=low
            elif d&512:
                lo=high
            if d&1024:
                hi=max(hi,lo)
        yield hi*16+lo


ADC=Circuit('adc','Simultaneous dual ADC conversion and next-sample high-water capture.',
 ('sample','held','done0','port0','done1','port1'),"""
reg [3:0] held,peak;
wire [3:0] port0=d[3:0],port1=d[7:4];
wire [3:0] sample;
wire done0=d[8],done1=d[9];
/*UPDATE*/
always @(posedge clk)
 if (rst) begin held<=0; peak<=0; end
 else begin
  held<=sample;
  if (d[10] && sample>peak) peak<=sample;
 end
assign y={8'd0,peak,held};
""",adc)


def link(seq,first):
    retry=backoff=0
    for rst,d in seq:
        if rst:
            retry=backoff=0
        else:
            clear=bool(d&2)
            inc=bool(d&1) and retry<7
            if inc and (first or not clear):
                retry+=1
            elif clear:
                retry=0
            if d&4:
                backoff=(1<<retry)-1
        yield (retry<<8)+backoff


LINK=Circuit('retry','Link retry counter saturates at seven. A command samples a backoff mask from the new count.',
 ('retries','tries','bad','more','restart','0'),"""
reg [2:0] tries;
reg [7:0] mask;
wire [2:0] more=tries+1;
wire [2:0] retries;
wire bad=d[0] && tries!=7,restart=d[1];
/*UPDATE*/
always @(posedge clk)
 if (rst) begin tries<=0; mask<=0; end
 else begin
  tries<=retries;
  if (d[2]) mask<=(8'd1<<retries)-1;
 end
assign y={5'd0,tries,mask};
""",link)


def uart(seq,first):
    word=held=0
    for rst,d in seq:
        prior=word
        if rst:
            word=held=0
        else:
            if d&1 and (first or not d&2):
                word=(word*2+d//4%2)%256
            elif d&2:
                word=d//256
            if d&8:
                held=prior
        yield held*256+word


SHIFT=Circuit('serializer','Serial test chain, parallel pattern injection and independent pre-edge snapshot.',
 ('shift_d','shift_q','advance','shifted','inject','parallel_in'),"""
reg [7:0] shift_q,snapshot;
wire advance=d[0],inject=d[1];
wire [7:0] shifted={shift_q[6:0],d[2]},parallel_in=d[15:8];
wire [7:0] shift_d;
/*UPDATE*/
always @(posedge clk)
 if (rst) begin shift_q<=0; snapshot<=0; end
 else begin
  shift_q<=shift_d;
  if (d[3]) snapshot<=shift_q;
 end
assign y={snapshot,shift_q};
""",uart)

CIRCUITS=(DMA,MAIL,LOCK,ADC,LINK,SHIFT)


def stream(seed):
    rng=Random(seed)
    for _ in range(128):
        yield 1,0
        for _ in range(32):
            yield 0,rng.randrange(65536)

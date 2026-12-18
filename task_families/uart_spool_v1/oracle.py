"""Independent list model and post-edge wire observations, including a complete drain."""
from collections import Counter,deque
from random import Random
from .generate import require
from research.phase_ii.challenge import bench

WIDTHS=(1,1,1,1,8,1,1,8,1,1)
OBLIGATIONS={'overflow','clear_collision','full_exchange','flush_ready','flush_busy',
             'flush_loss','reset_busy','reset_waiting','send','stall','no_bypass','drain'}


def schedule(c, seed):
    rng=Random(seed)
    length=16*(10+(c.framing=='8e1'))
    def byte():
        return rng.randrange(256)
    def idle(n):
        for _ in range(n):
            yield (1,0,0,0,byte())
    yield (0,1,1,1,byte())
    # Queue one, reset before it can leave, then flush at another free edge.
    yield (1,1,0,0,53)
    yield (0,1,0,0,100)
    yield from idle(1)
    yield (1,1,0,0,85)
    yield (1,1,1,0,17)
    for turn in range(3):
        yield (1,1,0,0,0x80+turn)
        yield (1,1,0,0,0x35)
        for j in range(1,c.depth):
            yield (1,1,0,0,0x35+j)
        yield (1,1,0,1,0xce)
        if turn==0:
            yield (1,1,1,0,byte())
            yield (1,1,1,1,byte())
        elif turn==1:
            yield from idle(length-c.depth)
            yield (1,1,0,1,byte())
        else:
            yield (0,0,0,0,byte())
        yield from idle(length*(c.depth+2))
    for _ in range(1200):
        yield (int(rng.randrange(400)!=0),int(rng.randrange(11)==0),int(rng.randrange(99)==0),
               int(rng.randrange(20)==0),byte())
    yield from idle((length+1)*(c.depth+2))


def model(c, schedule):
    waiting=[]
    serial=deque()
    loss=0
    hits=Counter()
    for reset_n,push,flush,clear,value in schedule:
        ready=int(not serial)
        valid=int(bool(waiting) and not flush)
        data=waiting[0] if waiting else 0
        if not reset_n:
            hits['reset_busy']+=bool(serial)
            hits['reset_waiting']+=bool(waiting)
            waiting.clear()
            serial.clear()
            loss=0
        else:
            if clear:
                loss=0
            if flush:
                hits['flush_loss']+=bool(loss)
                hits['flush_ready' if ready else 'flush_busy']+=bool(waiting)
                waiting.clear()
            else:
                hits['no_bypass']+=push and not waiting and ready
                hits['stall']+=valid and not ready
                if ready and valid:
                    hits['full_exchange']+=push and len(waiting)==c.depth
                    bits=[int(b) for b in format(waiting.pop(0),'08b')[::-1]]
                    if c.framing=='8e1':
                        bits.append(sum(bits)%2)
                    serial.extend(bit for bit in [0,*bits,1] for _ in range(16))
                    # The edge exiting the stop bit still samples ready low.
                    serial.append(1)
                    hits['send']+=1
                if push:
                    waiting.append(value)
                    if len(waiting)>c.depth:
                        hits['overflow']+=1
                        hits['clear_collision']+=clear
                        loss=1
                        waiting.pop(0 if c.overflow=='oldest' else -1)
        wire=serial.popleft() if serial else 1
        yield (reset_n,push,flush,clear,value,ready,valid,data,loss,wire)
    hits['drain']=not serial and not waiting
    require(all(hits[key] for key in OBLIGATIONS),'Missing directed activity')


MONITOR="""
logic rst_n,push,flush,clear_loss;
logic [7:0] byte_in,head;
logic take,available,alarm,line;
wire tx_ready,tx_valid,loss,tx;
wire [7:0] tx_data;
spool waiting(.*);
uart_tx transmitter(clk,rst_n,tx_valid,tx_data,tx_ready,tx);
task step;
begin
  {rst_n,push,flush,clear_loss,byte_in,take,available,head,alarm,line}=vectors[i];
  #4;
  if(rst_n) begin
    if(tx_ready!==take) begin $display("DIFF %0d ready %b %b",i,take,tx_ready); $finish; end
    if(tx_valid!==available) begin $display("DIFF %0d valid %b %b",i,available,tx_valid); $finish; end
    if(available && tx_data!==head) begin $display("DIFF %0d head %h %h",i,head,tx_data); $finish; end
  end
  #1; clk=1; #4;
  if(loss!==alarm) begin $display("DIFF %0d loss %b %b",i,alarm,loss); $finish; end
  if(tx!==line) begin $display("DIFF %0d serial %b %b",i,line,tx); $finish; end
  clk=0; #1;
end
endtask
"""


def material(c,seed):
    tb,inputs,n=bench(model(c,schedule(c,seed)),WIDTHS,MONITOR)
    return tb+c.sender,inputs,n

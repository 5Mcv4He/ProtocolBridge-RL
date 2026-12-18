"""Cycle-level serial TX and register-observer schedules."""
from pathlib import Path

from verifier.register_checker import campaign as register
from verifier.uart_tx import campaign_v5 as uart
from .challenge import bench, require


def frames(even):
    yield (0,0,0,1,1)
    yield (1,0,0,1,1)
    for byte in range(256):
        bits = [0]+[(byte >> i)&1 for i in range(8)]
        if even:
            bits.append(sum(bits)%2)
        bits.append(1)
        for i,bit in enumerate(bits):
            for tick in range(16):
                t = i*16+tick
                # The accepted byte must survive changing busy inputs.
                yield (1,int(t==0 or t%3!=1),(byte+17*t)%256,0,bit)
        yield (1,1,255-byte,1,1)
        if byte%2:
            yield (1,0,0,1,1)


def register_events(w1c):
    reset = 255 if w1c else 0
    for address in range(16):
        for value in range(256):
            yield (0,1,1,address,255,0,0)
            yield (1,1,0,address,~value&255,reset,0)
            yield (1,0,1,address,255,0,0)
            # Observe before a valid RW write can overwrite the spurious update.
            yield (1,1,0,address,0,reset,0)
            yield (1,1,1,address,value,127,0)
            expected = 255-value if w1c else value
            yield (1,1,0,address^8,255,reset,0)
            yield (1,1,0,address,255,expected,0)
            yield (1,1,0,address,0,expected,0)
            yield (1,1,1,address,85,0,0)
            expected = expected&170 if w1c else 85
            yield (1,1,0,address,0,expected,0)
            yield (1,1,0,address,0,expected^128,1)
            yield (1,0,0,address,0,0,1)


TX = """
logic rst_n,valid,accept,line;
logic [7:0] data;
wire ready,tx;
uart_tx dut(.*);
task step;
begin
  {rst_n,valid,data,accept,line}=vectors[i];
  #5; clk=1; #4;
  if(ready!==accept) begin $display("DIFF %0d ready %b %b",i,accept,ready); $finish; end
  if(tx!==line) begin $display("DIFF %0d frame %b %b",i,line,tx); $finish; end
  clk=0; #1;
end
endtask
"""
CHECKER = """
logic rst_n,event_valid,is_write,want;
logic [3:0] address;
logic [7:0] write_data,read_data;
wire error;
register_checker dut(.*);
task step;
begin
  {rst_n,event_valid,is_write,address,write_data,read_data,want}=vectors[i];
  #5; clk=1; #4;
  if(error!==want) begin $display("DIFF %0d verdict %b %b",i,want,error); $finish; end
  clk=0; #1;
end
endtask
"""


def assemble(row, text):
    task = row['task']
    root = Path('tasks')/task
    require((root/'spec.md').read_text()==text,'Event contract drift')
    if task in uart.TASKS:
        mode = '8e1' if uart.TASKS[task] else '8n1'
        src = Path('fixtures/uart_tx')
        def variant(label):
            return (src/'boundary_v1'/f'{label}_{mode}.sv').read_text()
        controls = dict(reference=(src/f'reference_{mode}.sv').read_text(),
                        alternate=variant('alternate'), early_stop=variant('early_stop_accept'))
        if mode=='8n1':
            controls['busy'] = (src/'bad_busy_accept.sv').read_text()
        return bench(frames(mode=='8e1'),(1,1,8,1,1),TX),controls,uart.source_policy
    vectors = register_events(register.TASKS[task]=='w1c')
    controls = {p.stem:p.read_text() for p in (root/'reference.sv', root/'alternate.sv',
                                              *sorted((root/'controls').glob('*.sv')))}
    return bench(vectors,(1,1,1,4,8,8,1),CHECKER),controls,register.source_policy

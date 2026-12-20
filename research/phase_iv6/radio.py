"""Supplementary open RFFE readback probe. Only replay frozen, reviewed designs."""
from pathlib import Path
import os
import subprocess
import tempfile
from time import monotonic
from hashlib import sha256

from verifier.rffe_register import campaign
from .coverage import require


def requests():
    """Small independent schedule including alias, persistence and reset challenges."""
    yield None
    for address in range(16):
        yield address, None
        yield address, (0xA5 ^ address)
    for address in reversed(range(16)):
        yield address, None
        yield address, (1 << (address % 8))
        yield address, None
    yield None
    for address in range(16):
        yield address, None


def packet(x, width):
    data = format(x, f'0{width}b')
    return data + str(1 - data.count('1') % 2)


def stimulus(task):
    require(task in campaign.TASKS, 'unsupported contract')
    clear = task == 'rffe_register_w1c_v1'
    body = []
    expected = []
    for event in requests():
        if event is None:
            cells = [255 if clear else 0] * 16
            body.append('reset_bus;')
            continue
        address, data = event
        command = 256 + (96 if data is None else 64) + address
        bits = packet(command, 12)
        if data is None:
            expected.append(packet(cells[address], 8))
        else:
            bits += packet(data, 8)
            cells[address] = cells[address] & ~data if clear else data
        body.append('start_frame;')
        body.extend(f'send_bit({bit});' for bit in bits+'0')
        if data is None:
            body.append('observe;')
    return TB.replace('/* schedule */', '\n'.join(body)), expected


TB = """`timescale 1ns/1ps
module observe_bus;
  reg clk=0, rst_n=0, sclk=0, master=0, listen=0;
  wire oe, value;
  wire sampled = oe ? value : master;
  rffe_register target(clk, rst_n, sclk, sampled, value, oe);
  always #1 clk = ~clk;
  always @(negedge clk)
    if ($time>8 && !listen && oe !== 0) begin
      $display("ownership"); $finish;
    end
  task reset_bus;
    begin rst_n=0; #126; rst_n=1; end
  endtask
  task start_frame;
    begin #2210; master=1; #500; master=0; #500; end
  endtask
  task send_bit(input bit data);
    begin sclk=1; master=data; #500; sclk=0; #500; end
  endtask
  task observe;
    integer i;
    begin
      listen=1;
      for(i=0;i<9;i=i+1) begin
        sclk=1; #499; $display("bit %b%b",oe,value); #1; sclk=0; #500;
      end
      $display("park %b%b",oe,value);
      sclk=1; #499; $display("park %b%b",oe,value); #1; sclk=0;
      #13; $display("release %b",oe); #1; listen=0; #486;
    end
  endtask
  initial begin
    /* schedule */
    #2100; $display("done"); $finish;
  end
endmodule
"""


def compare(text, expected):
    rows = [x for x in text.splitlines() if not x.startswith('observe.sv:')]
    if rows and rows[-1] == 'ownership':
        return 'ownership', len(rows)//12
    if len(rows) != 1 + len(expected)*12 or rows[-1] != 'done':
        return 'incomplete', None
    for i, payload in enumerate(expected):
        group = rows[i*12:i*12+12]
        if any(s not in ('bit 10','bit 11') for s in group[:9]):
            return 'undriven_or_unknown', i
        bits = ''.join(s[-1] for s in group[:9])
        if bits[:8] != payload[:8]:
            return 'payload', i
        if bits[-1] != payload[-1]:
            return 'parity', i
        if group[9:] != ['park 10','park 10','release 0']:
            return 'park', i
    return 'pass', None


def probe(task, source, prefix=None):
    require(campaign.source_policy(source) is None, 'unreviewable')
    tb, expected = stimulus(task)
    cc, sim = ['iverilog'], ['vvp']
    if prefix:
        root = Path(prefix).resolve()
        lib = root/'lib/ivl'
        cc, sim = [root/'bin/iverilog','-B',lib], [root/'bin/vvp','-M',lib]
    result = dict(source=sha256(source.encode()).hexdigest(),
                  bench=sha256(tb.encode()).hexdigest(), reads=len(expected))
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp)/'design.sv').write_text(source)
        (Path(tmp)/'observe.sv').write_text(tb)
        for step, cmd in [('compile',cc+['-g2012','-s','observe_bus','-o','unit','design.sv','observe.sv']),
                          ('simulation',sim+['unit'])]:
            begin = monotonic()
            try:
                run = subprocess.run(cmd, stdin=subprocess.DEVNULL, cwd=tmp, timeout=12,
                                     capture_output=True, env={'PATH':os.defpath,'TMPDIR':tmp})
            except subprocess.TimeoutExpired:
                return dict(result, status=step+'_timeout')
            result[step+'_seconds'] = monotonic() - begin
            if run.returncode:
                return dict(result, status=step+'_error')
    status, index = compare(run.stdout.decode(), expected)
    return dict(result,status=status,first_read=index,trace=sha256(run.stdout).hexdigest())

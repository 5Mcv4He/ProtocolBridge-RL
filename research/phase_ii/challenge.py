"""Independent, bounded pin challenges on the frozen APB and FIFO submissions.

The Python oracle produces expected observations before any submitted RTL runs.
The bench has no access to the original task test vectors or grade labels.
"""
import argparse
from collections import Counter
from itertools import product
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from time import monotonic

from task_families.apb_register_v1 import generate
from verification_components.register_source_v3.policy import source_policy as apb_policy
from verifier.fifo_checker import campaign_v2, campaign_v3
from .audit import fingerprint, require
from .report import STUDY, ck, load


def bank(task, text):
    wait = re.search(r'exactly \*\*(\d+)\*\* rising edges', text)
    registers = [dict(address=int(a,16), reset=int(b,16), write_mask=int(m,16), access=k.lower())
                 for a,b,m,k in re.findall(
                     r'\| `(0x\w+)` \| `(0x\w+)` \| `(0x\w+)` \| (RW|RO|W1C) \|', text)]
    contract = dict(task_id=task,wait_cycles=int(wait[1]),registers=registers)
    generate.validate(contract)
    require(generate.spec(contract) == text, 'Unrecognized register contract')
    return contract


def apb_vectors(contract):
    """Reset before each strobe so one early clear cannot mask later lane defects."""
    regs = {r['address']:r for r in contract['registers']}
    state = {}
    def txn(addr, write=False, data=0, lanes=0):
        pins = (1,1,0,int(write),addr,data,lanes)
        yield (*pins,0,0,0)
        for _ in range(contract['wait_cycles']):
            yield (1,1,1,*pins[3:],0,0,0)
        yield (1,1,1,*pins[3:],1,int(addr not in regs),state.get(addr,0))
        if addr in regs and write:
            reg = regs[addr]
            for bit in range(32):
                unit = 1 << bit
                if not (reg['write_mask'] & unit and lanes & (1 << (bit//8))):
                    continue
                if reg['access'] == 'rw':
                    state[addr] = (state[addr] & ~unit) | (data & unit)
                elif reg['access'] == 'w1c' and data & unit:
                    state[addr] &= ~unit
    for mask in range(16):
        for rst in (0,0,1):
            yield (rst,0,0,0,0,0,0,0,0,0)
        state.update({a:r['reset'] for a,r in regs.items()})
        for a in regs:
            yield from txn(a)
        for a in regs:
            for pattern in (0,0xffffffff,0x5aa58118,0x81007eff):
                yield from txn(a,True,pattern,mask)
                for peer in regs:
                    yield from txn(peer)
            # Single-bit address neighbors include both valid peers and alias hazards.
            for bit in range(32):
                addr = a ^ (1 << bit)
                if addr not in regs:
                    yield from txn(addr,True,0xffffffff,mask)
                    yield from txn(addr)
            for peer in regs:
                yield from txn(peer)


def fifo_vectors(depth):
    """Exhaust all abstract queues over two symbols, then force physical pointer rotation."""
    for size in range(depth+1):
        for word in product((0,255),repeat=size):
            for push,pop,new,old in product((0,1),(0,1),(0,255),(0,255)):
                yield (0,1,1,7,7,0)
                for item in word:
                    yield (1,1,0,item,0,0)
                bad = (pop and (not word or word[0] != old)) or (push and not pop and size == depth)
                yield (1,push,pop,new,old,int(bad))
                if bad:
                    yield (1,0,0,0,0,1)
                    yield (1,1,1,44,44,1)
                else:
                    after = word[pop:] + ((new,) if push else ())
                    for item in after:
                        yield (1,0,1,0,item,0)
                    yield (1,0,1,0,0,1)
    # A missing entry can read X. Legal retirements alone can then appear to
    # match in a four-state simulator. Require a mismatch at each physical phase.
    for offset in range(2*depth+1):
        yield (0,0,0,0,0,0)
        yield (1,1,0,0,0,0)
        for i in range(offset):
            yield (1,1,1,i+1,i,0)
        yield (1,0,1,0,offset ^ 128,1)
    for size in range(1,depth+1):
        yield (0,0,0,0,0,0)
        for i in range(size):
            yield (1,1,0,i,0,0)
        for i in range(256):
            yield (1,1,1,(i+size)%256,i,0)
        yield (0,1,1,0,0,0)
        yield (1,0,1,0,0,1)


FIFO = """
logic rst_n,push,pop,want;
logic [7:0] push_id,pop_id;
wire error;
fifo_checker dut(.*);
task step;
begin
  {rst_n,push,pop,push_id,pop_id,want}=vectors[i];
  #5; clk=1; #4;
  if(error!==want) begin $display("DIFF %0d verdict %b %b",i,want,error); $finish; end
  clk=0; #1;
end
endtask
"""
APB = """
logic rst_n,psel,penable,pwrite,ready,err;
logic [31:0] paddr,pwdata,data;
logic [3:0] pstrb;
wire [31:0] prdata;
wire pready,pslverr;
bridge dut(.*);
task step;
begin
  {rst_n,psel,penable,pwrite,paddr,pwdata,pstrb,ready,err,data}=vectors[i];
  #5;
  if(rst_n && pready!==ready) begin $display("DIFF %0d ready %b %b",i,ready,pready); $finish; end
  if(ready && pslverr!==err) begin $display("DIFF %0d response %b %b",i,err,pslverr); $finish; end
  if(ready && (err || !pwrite) && prdata!==data) begin
    $display("DIFF %0d readback %h %h",i,data,prdata); $finish;
  end
  clk=1; #4;
  if(!rst_n && pready!==0) begin $display("DIFF %0d reset 0 %b",i,pready); $finish; end
  clk=0; #1;
end
endtask
"""


def bench(vectors, widths, body):
    lines = []
    for row in vectors:
        require(len(row)==len(widths), 'Wrong vector')
        word = ''.join(f'{x:0{w}b}' for x,w in zip(row,widths))
        require(len(word)==sum(widths) and set(word)<={'0','1'}, 'Out of range')
        lines.append(word)
    n = len(lines)
    require(n > 0, 'No activity')
    tb = f"""module monitor;
logic clk=0;
integer i;
logic [{sum(widths)-1}:0] vectors [0:{n-1}];
{body}
initial begin
  $readmemb("input.mem",vectors);
  for(i=0;i<{n};i=i+1) step;
  $display("COMPLETE %0d",i);
  $finish;
end
endmodule
"""
    return tb, '\n'.join(lines)+'\n', n


def assemble(row, spec):
    if row['file']=='checker.sv':
        depth = int(re.fullmatch('fifo_checker_d([1235])_v1',row['task'])[1])
        root = Path('tasks')/row['task']
        require((root/'spec.md').read_text()==spec,'FIFO contract drift')
        controls = {p.stem:p.read_text() for p in (root/'reference.sv', root/'alternate.sv',
                                                  *sorted((root/'controls').glob('*.sv')))}
        policy = campaign_v2.source_policy if depth in (2,3) else campaign_v3.source_policy
        return bench(fifo_vectors(depth),(1,1,1,8,8,1),FIFO), controls, policy
    c = bank(row['task'],spec)
    faults = ['alias','no_error','ignore_strobe','bad_reset']
    if c['wait_cycles']:
        faults.append('no_wait')
    for reg in c['registers']:
        if reg['access']=='ro':
            faults.append('ro_write')
        if reg['access']=='w1c':
            faults.append('w1c_rw')
        if reg['access']=='rw' and reg['write_mask'] != 0xffffffff:
            faults.append('reserved_write')
    controls = dict(reference=generate.rtl(c),alternate=generate.rtl(c,True))
    controls.update({f:generate.rtl(c,True,f) for f in faults})
    return bench(apb_vectors(c),(1,1,1,1,32,32,4,1,1,32),APB), controls, apb_policy


def interpret(output, n):
    marks = [s.strip() for s in output.splitlines() if s.startswith(('DIFF ','COMPLETE '))]
    if marks == [f'COMPLETE {n}']:
        return dict(status='pass', observations=n)
    if len(marks)==1:
        m = re.fullmatch(r'DIFF (\d+) (\w+) ([0-9a-fxz]+) ([0-9a-fxz]+)',marks[0])
        if m and int(m[1]) < n and m[3] != m[4]:
            return dict(status='counterexample', index=int(m[1]), check=m[2], expected=m[3], actual=m[4])
    return dict(status='inconclusive')


def simulate(prefix, material, source):
    tb, vectors, n = material
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d/'input.mem').write_text(vectors)
        (d/'monitor.sv').write_text(tb)
        (d/'dut.sv').write_text(source)
        cc, run = ['iverilog'], ['vvp']
        if prefix:
            lib = prefix.resolve()/'lib/ivl'
            cc = [prefix.resolve()/'bin/iverilog','-B',lib]
            run = [prefix.resolve()/'bin/vvp','-M',lib]
        times = {}
        for name, args in [('compile',cc+['-g2012','-s','monitor','-o','unit','monitor.sv','dut.sv']),
                           ('simulation',run+['unit'])]:
            start = monotonic()
            try:
                result = subprocess.run(args, cwd=d, timeout=10, stdin=subprocess.DEVNULL,
                                        capture_output=True, text=True, env={'PATH':os.defpath,'TMPDIR':tmp})
            except subprocess.TimeoutExpired:
                return dict(status=name+'_timeout', **times)
            times[name+'_s'] = monotonic()-start
            if result.returncode:
                return dict(status=name+'_error', **times)
        return dict(**interpret(result.stdout,n), **times)


def cases(rows, suite='state'):
    if suite == 'events':
        from .events import assemble as build
        scope = {('finite-uart-task-v1','finite'),('register-checker-v1','finite')}
    elif suite == 'transfer':
        from .transfer import assemble as build
        scope = {('finite_ahb_apb_v1','generated')}
    else:
        build = assemble
        scope = {('apb-register-contract-v1','generated'),('fifo-checker-v1','finite')}
    known = {}
    for row in rows:
        if not row['submitted'] or (row['family'],row['kind']) not in scope:
            continue
        data = ck.read(STUDY/'training'/(row['trial']+'.json'))
        task = row['task']
        if task not in known:
            material, controls, policy = build(row,data['initial']['spec.md'])
            known[task] = material,policy
            for name, content in controls.items():
                yield task,name,material,content,policy
        else:
            material, policy = known[task]
        require(fingerprint(data['submission'])==row['source'],'Changed submission')
        yield task,row['trial'],material,data['submission'],policy


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prefix', type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--suite',choices=['state','transfer','events'],default='state')
    args = p.parse_args()
    rows,_ = load()
    counts = Counter()
    with args.out.open('x') as out:
        for task,case,material,src,guard in cases(rows,args.suite):
            if guard(src):
                result = dict(status='source_gate')
            else:
                result = simulate(args.prefix,material,src)
            counts[result['status']] += 1
            print(json.dumps(dict(task=task, case=case, source=fingerprint(src),
                                  bench=fingerprint(material[0]), vectors=fingerprint(material[1]),
                                  **result)),file=out,flush=True)
    print(counts)


if __name__=='__main__':
    main()

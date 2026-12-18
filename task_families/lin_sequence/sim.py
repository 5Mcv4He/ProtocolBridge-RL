"""Only reserialized, allowed one-bit equations run. Independently observe the HDL state."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
from . import model as m
from .model import require, fingerprint, controls, logic, verify

# Separate named wires and command encoding for the simulator.
SIGNALS = {
    'mailbox':dict(receive='complete selected good',drain='drain',bad='complete selected',
                   foreign='complete good',clear='clear',exchange='drain complete selected good',
                   receive_clear='complete selected good clear',drain_clear='drain clear'),
    'reply':dict(request='valid header selected',foreign='valid header',abort='cancel',
                 retire='finish good',fail='finish',retry='valid header selected finish',
                 retire_abort='cancel finish good',retire_request='valid header selected finish good'),
    'notify':dict(error='complete selected',ack='ack',masked='masked complete selected',
                  ack_error='ack complete selected',foreign='complete',good='complete selected good',
                  overflow='complete selected good full',ack_masked='ack masked complete selected')
}


def top(case,seq,role):
    c = case.c
    state = m.STATE[c.kind]
    ext = [k for k in c.inputs if k not in state]
    hdr,drive,changes,probe = [],[],[],[]
    for i,d in enumerate(case.devices):
        src = d.source or controls.program(c,'alternate')
        rtl = verify.circuit(c,logic.parse(src.encode(),c.inputs,c.outputs))
        hdr.append(rtl.replace('module policy(',f'module policy{i}('))
        args = [n+str(i) if n in state else n for n in c.inputs]
        args.extend([f'q{i}[{b}]' for b in (2,1,0)])
        drive.extend(f'reg {k}{i}=0;' for k in state)
        drive.append(f'wire [2:0] q{i}; policy{i} unit{i}({",".join(args)});')
        probe.extend(k+str(i) for k in state)
        probe.append(f'q{i}')
        if c.kind=='mailbox':
            changes.append(f'valid{i} <= q{i}[1] | (valid{i} & ~q{i}[2]); sticky{i} <= q{i}[0];')
        elif c.kind=='reply':
            changes.append(f'busy{i} <= q{i}[0];')
        else:
            changes.append(f'pending{i} <= q{i}[1];')
    width = len(case.devices)*(len(state)+3)
    setup,hold = dict(public=(2,2),terminal=(4,1),heldout=(1,5))[role]
    stimuli = []
    for j,cmd in enumerate(seq,1):
        high = set(SIGNALS[c.kind][cmd].split())
        require(high<=set(ext),'Unknown stimulus pin')
        stimuli.append(' '.join(f'{n}={int(n in high)};' for n in ext))
        stimuli.append(f'#{setup}; snapshot={{{",".join(probe)}}}; step={j}; clk=1; #{hold}; clk=0; #1;')
    return f"""`timescale 1ns/1ns
{''.join(hdr)}
module monitor;
reg clk=0;
reg {','.join(ext)};
{chr(10).join(drive)}
always @(posedge clk) begin
 {chr(10).join(changes)}
end
reg [{width-1}:0] snapshot;
reg [3:0] step=0;
initial begin
 $dumpfile("event.vcd"); $dumpvars(0,snapshot,step);
 {chr(10).join(stimuli)}
 $display("END {len(seq)}"); $finish;
end
endmodule
""",width,[setup+j*(setup+hold+1) for j in range(len(seq))]


def sampled(text,width,times):
    """Fixed two-vector dump only. Repeated values need not produce transitions."""
    names = {}
    values = {}
    rows = []
    tick = -1

    def finish():
        if tick in times:
            require(tick==times[len(rows)] and int(values['step'],2)==len(rows)+1,
                    'Missed clock')
            value = values['snapshot']
            require(len(value)<=width and set(value)<={'0','1'},'Unknown or wide sample')
            rows.append(value.zfill(width))
    for line in text.splitlines():
        if line.startswith('$var '):
            _,kind,bits,symbol,label,*_ = line.split()
            require(kind=='reg' and label in ('snapshot','step') and symbol not in names
                    and int(bits)==(width if label=='snapshot' else 4),'Wrong VCD schema')
            names[symbol] = label
        elif line.startswith('#'):
            finish()
            require(int(line[1:])>tick,'Unordered VCD')
            tick = int(line[1:])
        elif line.startswith('b'):
            value,symbol = line.split()
            values[names[symbol]] = value[1:]
    finish()
    require(len(names)==2 and len(rows)==len(times),'Incomplete dump')
    return rows


def execute(case,seq,role,prefix=None):
    body,width,times = top(case,seq,role)
    cc,run = ['iverilog'],['vvp']
    if prefix:
        lib = prefix.resolve()/'lib/ivl'
        cc,run = [prefix.resolve()/'bin/iverilog','-B',lib],[prefix.resolve()/'bin/vvp','-M',lib]
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d/'bench.sv').write_text(body)
        costs = {}
        for k,cmd in [('compile',cc+['-g2012','-s','monitor','-o','unit','bench.sv']),
                      ('simulation',run+['unit'])]:
            start = time.monotonic()
            p = subprocess.run(cmd,cwd=d,env=dict(PATH=os.defpath,TMPDIR=tmp),capture_output=True,
                               text=True,stdin=subprocess.DEVNULL,timeout=10)
            costs[k+'_s'] = time.monotonic()-start
            require(p.returncode==0,'Open tool failed: '+k)
        require(p.stdout.splitlines().count(f'END {len(seq)}')==1,'No completion')
        rows = sampled((d/'event.vcd').read_text(),width,times)
    states = m.initial(case.devices)[0]
    visible = []
    histories = [[] for _ in states]
    for j,(row,(node,outs)) in enumerate(zip(rows,m.trace(case.devices,seq))):
        parts = [row[h:h+width//3] for h in range(0,width,width//3)]
        require(parts==[''.join(map(str,state+out)) for state,out in zip(states,outs)],
                'HDL control trace disagrees with state model')
        for i,word in enumerate(parts):
            histories[i].append(word[-3:])
        visible.append(dict(cycle=j+1,cmd=seq[j],A=parts[1],B=parts[2]))
        states = node[0]
    distinct = len({tuple(h) for h in histories})
    cause = case.objective(seq)
    require((distinct==3)==(cause!='collision'),'Observation mismatch')
    return dict(bench=fingerprint(body),steps=len(rows),dump=fingerprint('\n'.join(rows)),
                distinct=distinct,actual=visible,cause=cause,**costs)

"""Discover finite input/output domains and measure complete Boolean behaviors."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re
from .assets import pin, require
from .screen import command, eligible, strip_comments

PORT = re.compile(r'(input|output)\s+(?:(?:wire|logic|reg|signed|unsigned)\s+)*(?:\[\s*(\d+)\s*:\s*0\s*\]\s*)?(\w+)$')
MAP = 'hierarchy -check -auto-top; proc; flatten; opt; check -assert; synth -noabc; check -assert; write_json graph.json'


def interface(src):
    if eligible(src)!='module':
        return
    code = strip_comments(src).strip()
    top = re.match(r'module\s+([a-zA-Z_]\w*)\s*\(([^;]+)\)\s*;',code)
    if not top or not code.endswith('endmodule') or re.search(
            r'\b(?:posedge|negedge|always_ff|always_latch|force|release|wait|fork)\b|#',code):
        return
    ports = [PORT.fullmatch(x.strip()) for x in top[2].split(',')]
    if not all(ports):
        return
    pins = tuple((m[1],m[3],int(m[2] or 0)+1) for m in ports)
    ni,no = (sum(w for k,_,w in pins if k==d) for d in ('input','output'))
    if 0<ni<=12 and 0<no<=32:
        return top[1],pins,ni,no


def exhaustive(src,sig):
    top,pins,ni,no = sig
    wires = '\n'.join(f"{'reg' if k=='input' else 'wire'} [{w-1}:0] {name};"
                      for k,name,w in pins)
    inside,outside = [','.join(n for k,n,_ in pins if k==d) for d in ('input','output')]
    conn = ','.join('.'+name+'('+name+')' for _,name,_ in pins)
    bench = f"""module pb6_test;
{wires}
{top} dut({conn});
integer pb6_i;
initial begin
  for (pb6_i=0;pb6_i<{1<<ni};pb6_i=pb6_i+1) begin
    {{{inside}}}=pb6_i; #1;
    $display("%b",{{{outside}}});
  end
  $finish(0);
end
endmodule
"""
    iv = Path(os.environ['IV']).resolve()
    with TemporaryDirectory() as tmp:
        env = dict(PATH=os.defpath,TMPDIR=tmp)
        (Path(tmp)/'a.sv').write_text(strip_comments(src))
        (Path(tmp)/'tb.sv').write_text(bench)
        rc,log,tc = command([iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-s','pb6_test',
                             '-o','sim','tb.sv','a.sv'],env,tmp)
        if rc:
            return dict(status='compile',diagnostic=pin(log))
        if rc is None:
            return dict(status='timeout')
        rc,data,ts = command([iv/'bin/vvp','-M',iv/'lib/ivl','sim'],env,tmp)
        if rc!=0:
            return dict(status='simulation')
    answers = data.splitlines()
    if len(answers)!=1<<ni or any(len(word)!=no or set(word)-set('01') for word in answers):
        return dict(status='indeterminate')
    return dict(status='resolved',behavior=pin(str((ni,no))+data),words=data,
                compile_s=tc,simulation_s=ts)


def metrics(mod,sig):
    """Count actual mapped cells and longest logic depth, refusing state and loops."""
    ports=mod['ports']
    expected={n:(d,w) for d,n,w in sig[1]}
    require({n:(p['direction'],len(p['bits'])) for n,p in ports.items()}==expected,'Ports')
    depth={'0':0,'1':0}
    for p in ports.values():
        if p['direction']=='input':
            depth.update(dict.fromkeys(p['bits'],0))
    cells = list(mod['cells'].values())
    todo = cells
    while todo:
        pending=[]
        for cell in todo:
            if not re.fullmatch(r'\$_(?:AND|NOT|OR|XOR|XNOR|MUX|NMUX|NAND|NOR|ANDNOT|ORNOT)_',cell['type']):
                return dict(status='non_boolean_cell',cell=cell['type'][:32])
            inputs = [b for port,bits in cell['connections'].items() if port!='Y' for b in bits]
            if all(x in depth for x in inputs):
                out,=cell['connections']['Y']
                require(out not in depth,'Multiple drivers')
                depth[out]=1+max(depth[i] for i in inputs)
            else:
                pending.append(cell)
        if len(pending)==len(todo):
            return dict(status='unresolved_graph')
        todo=pending
    outputs=[b for p in ports.values() if p['direction']=='output' for b in p['bits']]
    if not all(x in depth for x in outputs):
        return dict(status='undefined')
    return dict(status='mapped',cells=len(cells),depth=max(depth[b] for b in outputs))


def yosys(tmp,script):
    return command([os.environ['YS'],'-Q','-T','-p',script],dict(os.environ,TMPDIR=tmp),tmp,60)


def mapped(src,sig):
    with TemporaryDirectory() as tmp:
        (Path(tmp)/'unit.sv').write_text(strip_comments(src))
        rc,log,seconds=yosys(tmp,'read_verilog -sv unit.sv; '+MAP)
        if rc!=0:
            return dict(status='synthesis_rejected' if rc and rc>0 and 'ERROR:' in log else 'unknown',
                        log=pin(log),seconds=seconds)
        graph=json.loads((Path(tmp)/'graph.json').read_bytes())['modules']
        return dict(metrics(graph[sig[0]],sig),seconds=seconds)


def prove(a,b):
    sig=interface(a)
    require(sig and sig==interface(b),'Different interfaces')
    with TemporaryDirectory() as tmp:
        for name,text in [('a',a),('b',b)]:
            (Path(tmp)/(name+'.sv')).write_text(strip_comments(text))
        script=''.join(f'read_verilog -sv {name}.sv; rename {sig[0]} pb_{name}; ' for name in ('a','b'))
        script+='proc; opt; check -assert; miter -equiv -flatten pb_a pb_b pb_check; hierarchy -top pb_check; opt; sat -prove trigger 0 -show-inputs'
        rc,log,t=yosys(tmp,script)
    status='unknown'
    if rc==0:
        if 'SAT proof finished - no model found: SUCCESS!' in log:
            status='equivalent'
        elif 'SAT proof finished - model found: FAIL!' in log:
            status='distinct'
    return dict(status=status,seconds=t,log=pin(log))

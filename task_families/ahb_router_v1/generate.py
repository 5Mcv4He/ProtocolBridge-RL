"""Generate a complete finite routed-conversion candidate, never admission."""
import argparse,hashlib,json
from pathlib import Path
from .contract import validate,envelope,obligations
from .materials import CONTROLS,reference,initial,input_rows,vector_text
from .checker import render
ROOT=Path(__file__).resolve().parents[2]
SOURCES=['task_families/ahb_router_v1/'+n for n in ('__init__.py','contract.py','materials.py','checker.py','generate.py')]+[
 'task_families/ahb_to_apb_v1/generate.py','task_families/ahb_to_apb_v1/contract.py','task_families/ahb_to_apb_v1/bridge.sv.in','task_families/ahb_to_apb_v1/grade_tb.py','task_families/ahb_to_apb_v1/tb.sv.in']
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()

def save(p,x):Path(p).write_text(json.dumps(x,indent=2)+'\n')


def spec(c):
    return '''# AHB-Lite conversion with independently selected APB4 targets

Implement bridge using exactly workspace/bridge.sv ports. A single rising-edge
clock and active-low synchronous reset serve all interfaces. One 32-bit,
little-endian AHB-Lite slave serves one master; HREADY is hreadyout and hsel is
high on this point-to-point segment. Accept htrans[1] requests only when hreadyout
is high at a rising edge. HWDATA belongs to the following data phase. A new
address may overlap retirement of the preceding response. IDLE is htrans=0.
Only aligned SINGLE transfers; no bursts, BUSY, locks or arbitration. Valid
upstream sizes are 1,2,4 bytes; supported sizes are %s. Other sizes in that input
domain return exactly a two-cycle ERROR without external APB activity.

## Routing and data contract

There are %d APB4 targets, indexed in this order:
%s

For each mapped request select exactly one target. Its PADDR is the containing
local word: floor((HADDR - that target's base)/4)*4. Windows do not overlap;
any gap or address outside them produces AHB ERROR with no external PSEL.
The complete requested byte interval must fit in one target. PSEL is a packed
vector; PENABLE, PADDR, PWRITE, PWDATA, PSTRB and PPROT are shared output signals.
PREADY/PSLVERR vectors and packed PRDATA[target][31:0] are independent inputs.
Never use any unselected target's ready, error or read data. Unselected response
values are arbitrary and need not agree with the active target.

A mapped request issues exactly one Setup cycle (selected PSEL, PENABLE=0),
then Access until the selected PREADY. Hold selection, local address, direction,
data, byte enables and protection through all Access cycles. PPROT=0. PSTRB
selects exactly the addressed lanes on writes and is zero for reads. HWDATA
and PWDATA remain lane-positioned, not shifted down. Unused APB write lanes
must be defined but their values do not update memory. Only addressed AHB
read lanes matter. Target memories are independent even at equal local offsets.

Return selected PRDATA on successful reads; selected PSLVERR returns ERROR.
A successful response has HRESP=0. ERROR lasts exactly two data-phase cycles:
HRESP=1,HREADY=0 followed by HRESP=1,HREADY=1. For a mapped transfer, AHB retirement must occur on a later edge than
external APB completion. Targets provide PREADY within 8 Access cycles; complete
a noncancelled request within 32 edges after acceptance. Internal waits are
allowed. There is one active AHB data phase and one external APB executor.

## Reset and task boundary

A sampled reset cancels uncompleted work. After that edge all PSEL/PENABLE are
low, HRESP=0 and HREADY=1. External writes already completed before reset are
not rolled back and must not be repeated. This includes reset between APB
completion and AHB retirement, independently for every target. Target storage
is persistent across bridge reset. After reset accept fresh requests normally.

Edit only workspace/bridge.sv. It may contain project-owned submodules within
that file. No auxiliary executable code, file IO or modifications to the verifier
are permitted. Public feedback never replaces independent terminal evaluation.
The generated package is a candidate, not an admitted/runnable task until its
functional, resource and environment qualifications match actual evidence.
'''%(c['transfer_bytes'],len(c['windows']),'\n'.join('- Target %d: [0x%08x, 0x%x), %d bytes.'%(i,b,b+n,n) for i,(b,n) in enumerate(c['windows'])))


def generate(c,out):
    validate(c);out=Path(out);out.mkdir(parents=True,exist_ok=False);(out/'controls').mkdir();(out/'workspace').mkdir();(out/'inputs').mkdir()
    save(out/'contract.json',c);save(out/'obligations.json',obligations(c));(out/'spec.md').write_text(spec(c));(out/'workspace/bridge.sv').write_text(initial(c))
    rows=[];counts=[];env=envelope(c);has_hole=sum(n for b,n in c['windows'])<env['size']
    for name,fault,registered in CONTROLS+[('initial_template',9,False)]:
        if fault==5 and not has_hole or fault==6 and c['transfer_bytes']==[4]:continue
        text=initial(c) if fault==9 else reference(c,registered,fault)
        (out/'controls'/(name+'.sv')).write_text(text);rows.append(dict(name=name,fault=fault,positive=fault==0,source_sha256=sha(out/'controls'/(name+'.sv'))))
    for i in range(len(c['windows'])):
        data=input_rows(c,i);counts.append(len(data));save(out/'inputs'/('target-%d.json'%i),data);(out/'inputs'/('target-%d.txt'%i)).write_text(vector_text(data))
    if len(set(counts))!=1:raise ValueError('Rotated target suites must preserve bounded request count')
    (out/'tb.sv').write_text(render(c,counts[0]))
    manifest=dict(schema='ahb-router-candidate-v1',admitted=False,task_id=c['task_id'],family='ahb_router_v1',requests=counts[0],targets=len(c['windows']),controls=rows,
        sources={n:sha(ROOT/n) for n in SOURCES},files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    save(out/'manifest.json',manifest);return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('contract');p.add_argument('out');a=p.parse_args();print(json.dumps(generate(json.loads(Path(a.contract).read_text()),a.out)))

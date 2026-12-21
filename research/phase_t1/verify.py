"""Independent HDL execution, exhaustive local oracle and explicit error accounting."""
from functools import lru_cache
from pathlib import Path
import subprocess
import tempfile
import time

from task_families.lin_service import logic
from .contracts import CATALOG, domain, expected


def parse(name, text):
    pins, out = CATALOG[name][:2]
    if "'" in text:
        raise logic.Invalid('literal not allowed')
    if '^~' in text or '~^' in text:
        raise logic.Invalid('ambiguous operator')
    tree, = logic.parse(text.encode(), pins.split(), [out])
    return tree


@lru_cache(maxsize=4096)
def emulate(name, text):
    tree = parse(name,text)
    ins = CATALOG[name][0].split()
    return tuple(logic.evaluate(tree,dict(zip(ins,p))) for p in domain(name))


@lru_cache(maxsize=320)
def oracle(name, index):
    return tuple(expected(name,index,p) for p in domain(name))


def boundary(name,p):
    # Specific simultaneous inputs, defined independently of candidate and reference values.
    a,b,c,d,e,f,g = p[:7]
    return bool(dict(fifo=a and b and c,irq=b and c,apb=a and b and c and (f or not e),
                     dma=a and b and c and (e or f),scan=b and d,burst=a and b and (d or f),
                     stamp=b and c,slots=a and b and (c or e),watch=a and b and d,
                     raster=a and b and c)[name])


@lru_cache(maxsize=4096)
def simulate(prefix, name, text):
    """Raw assignment runs only after closed grammar parsing and identifier allowlisting."""
    parse(name, text)
    pins, out = CATALOG[name][:2]
    count = 1 << len(pins.split())
    code = f"""module test;
reg {','.join(pins.split())};
wire {out};
{text}
integer i;
initial begin
for (i=0; i<{count}; i=i+1) begin
  {{{','.join(pins.split())}}}=i;
  #1 $display("%b", {out});
end
end
endmodule
"""
    lib = prefix.resolve()/'lib/ivl'
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp,'test.sv').write_text(code)
        for command in ([prefix.resolve()/'bin/iverilog','-B',lib,'-g2012','-o','sim','test.sv'],
                        [prefix.resolve()/'bin/vvp','-M',lib,'sim']):
            result = subprocess.run(command, cwd=tmp, capture_output=True, timeout=4, check=True)
        output = tuple(map(int,result.stdout.splitlines()))
    if len(output)!=count or output != emulate(name, text):
        raise RuntimeError('Simulator and parser disagree')
    return output


def grade(row, text, prefix=None):
    start=time.monotonic()
    name=row['object']
    wanted=oracle(name,row['index'])
    base=emulate(name,row['initial']) if row.get('initial') else None
    result=dict(delivered=bool(text.strip()),syntax=False,compiled=None,executable=False,
                reward=None,total=len(wanted),errors=None,boundary_errors=None,
                eliminated=None,new_errors=None,timeout=False,category='invalid')
    try:
        parse(name,text)
        result['syntax']=True
        if prefix is not None:
            got=simulate(prefix,name,text)
            result['compiled']=True
        else:
            got=emulate(name,text)
        wrong={i for i,(x,y) in enumerate(zip(wanted,got,strict=True)) if x!=y}
        edges={i for i,p in enumerate(domain(name)) if boundary(name,p)}
        result.update(executable=True,category='wrong' if wrong else 'pass',reward=int(not wrong),
                      errors=len(wrong),boundary=len(edges),boundary_errors=len(wrong & edges))
        if base is not None:
            old={i for i,(x,y) in enumerate(zip(wanted,base,strict=True)) if x!=y}
            result.update(original=len(old),eliminated=len(old-wrong),new_errors=len(wrong-old))
    except logic.Invalid as error:
        result['reason']=str(error)
    except subprocess.TimeoutExpired:
        result.update(category='timeout',timeout=True)
    # Tool failures or semantic disagreements halt the run instead of creating false zeros.
    result['seconds']=time.monotonic()-start
    return result

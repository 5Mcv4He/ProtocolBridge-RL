"""Check the fault-free signature, then grade fully specified pin coverage."""
import json
from pathlib import Path
import re

from task_families.sampled_cell.session import stable
from research.phase_ii import intervention as v, challenge
from research.phase_ii.audit import require, fingerprint
from . import design as c, stil


def identity():
    files = [Path(p.__file__) for p in (challenge,c,stil)]+[Path(__file__)]
    return {str(p.relative_to(Path(__file__).parents[2])):v.sha(p) for p in files}


def encode(cone,mode):
    return json.dumps(c.vectors(cone,mode).splitlines(),indent=2)+'\n'


def parse(cone,text):
    if len(text)>4096 or not text.isascii():
        return None
    try:
        values = json.loads(text)
    except (ValueError,RecursionError):
        return None
    pattern = re.compile(r'[01]{%d} [01]{%d}'%(len(cone.pins),len(cone.outputs)))
    if (not isinstance(values,list) or not 1<=len(values)<=64
            or any(type(z)!=str or not pattern.fullmatch(z) for z in values)):
        return None
    return [tuple(s.split()) for s in values]


def evaluate(p,rows):
    faults = c.masks(p)
    seen = wrong = 0
    for word,expected in rows:
        seen |= faults[word]
        wrong += int(p.read(word)!=expected)
    if wrong:
        return 'transition_mismatch',wrong,seen
    if seen!=c.full(p) or len(rows)>len(c.optimum(p)):
        return 'insufficient_detection',wrong,seen
    return 'pass',wrong,seen


def module(p):
    """Each site gets a distinct physical instance or output mask."""
    ni,no,nf = len(p.pins),len(p.outputs),len(p.sites)
    lines = [f'module bank(input wire [{ni-1}:0] pi,output wire [{no-1}:0] po,'
             f'output wire [{nf-1}:0] hits);']
    def instance(node,out,bad=None):
        args = [f"1'b{bad[1]}" if bad and name==bad[0] else f'pi[{ni-i-1}]'
                for i,name in enumerate(p.pins)]+[f'{out}[{no-j-1}]' for j in range(no)]
        return f"{p.name} {node}({','.join(args)});"
    lines.append(instance('nominal','po'))
    for j,site in enumerate(p.sites):
        name,value = site
        if name in p.outputs:
            rhs = f"po[{no-p.outputs.index(name)-1}] != 1'b{value}"
        else:
            bus = f'y{j}'
            lines.append(f'wire [{no-1}:0] {bus};')
            lines.append(instance(f'fault{j}',bus,site))
            rhs = f'po!={bus}'
        lines.append(f'assign hits[{j}] = {rhs};')
    return p.netlist()+'\n'.join(lines+['endmodule',''])


def bench(p,rows,role):
    """Cross-check every expected error and full detection bitmap, without
    taking predicted bits as the HDL result. Only trusted binary data enters."""
    ni,no,nf = len(p.pins),len(p.outputs),len(p.sites)
    if role=='terminal':
        rows = list(reversed(rows))
    elif role=='heldout':
        rows = rows[1::2]+rows[::2]
    else:
        require(role=='public','Unexpected schedule')
    n = len(rows)
    vectors = ''
    for pat,want in rows:
        vectors += pat+want+str(int(want!=p.read(pat)))+format(c.masks(p)[pat],f'0{nf}b')+'\n'
    tb = f"""module monitor;
reg [{ni+no+nf}:0] rows [0:{n-1}];
reg [{ni-1}:0] drive;
wire [{no-1}:0] actual;
reg [{no-1}:0] compare;
reg [{nf-1}:0] predictions;
reg mismatch;
wire [{nf-1}:0] observed;
integer i;
bank gates(drive,actual,observed);
initial begin
 $readmemb("input.mem",rows);
 for(i=0;i<{n};i=i+1) begin
  {{drive,compare,mismatch,predictions}}=rows[i];
  #2;
  if ({{actual!=compare,observed}}!=={{mismatch,predictions}}) begin
   $display("DIFF %0d bitmap %b %b",i,{{mismatch,predictions}},{{actual!=compare,observed}});
   $finish;
  end
 end
 $display("COMPLETE {n}"); $finish;
end
endmodule
"""
    return tb,vectors,n


class Grader:
    def __init__(self,cone,prefix=None):
        self.c,self.prefix,self.files = cone,prefix,identity()

    def evaluate(self,path,role):
        p = self.c
        require(self.files==identity() and role in ('public','terminal','heldout'),'Unbound role')
        base = dict(task_id=p.name,evaluation_role=role,source_sha256=v.sha(path),
                    method='pin-atpg-1',verifier=self.files)
        rows = parse(p,path.read_bytes().decode())
        if not rows:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        what,wrong,mask = evaluate(p,rows)
        emitted = stil.emit(p.pins,p.outputs,rows)
        material = bench(p,rows,role)
        result = challenge.simulate(self.prefix,material,module(p))
        require(result['status']=='pass' and result['observations']==len(rows),'Unconfirmed fault map')
        return dict(base,reward=int(what=='pass'),category=what,verification_complete=True,
                    failed_patterns=wrong,detected=mask,total=c.full(p),observation=result,
                    artifact=fingerprint(emitted),bench=fingerprint(material[0]),
                    inputs=fingerprint(material[1]),implementation=fingerprint(module(p)))

    def grade(self,path,dest,role):
        dest.mkdir()
        src = dest/'patterns.json'
        src.write_bytes(path.read_bytes())
        result = self.evaluate(src,role)
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        r = v.read(dest/'result.json')
        require(r['source_sha256']==h and stable(r)==stable(self.evaluate(dest/'patterns.json',role)),
                'Changed pattern receipt')
        return r

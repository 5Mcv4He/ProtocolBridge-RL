"""Prove port equivalence while allowing an internal parity difference for non-OK ACK."""
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import json
import re
from . import interval
from .holdout import REPORT
from ..archive import save
from research.phase_vi.cones import yosys
from research.phase_vi.assets import require,pin


def pair(left,right):
    units=[]
    for name,src in [('a',left),('b',right)]:
        require(src.count('module target(')==1 and src.count('endmodule')==1,'Bad source')
        units.append(src.replace('module target(',f'module {name}(output wire [41:0] state,output wire parity_out,\n')
                     .replace('endmodule','assign state={offset,ack,payload,failed};\nassign parity_out=parity;\nendmodule'))
    return '\n'.join(units)+"""
module compare(input clk,rst,park,owned,line_bit,output relation,output equal_ports);
wire [41:0] u,v;
wire p,q;
wire [34:0] x,y;
a dut1(u,p,clk,rst,park,owned,line_bit,x[34],x[33],x[32],x[31:0]);
b dut2(v,q,clk,rst,park,owned,line_bit,y[34],y[33],y[32],y[31:0]);
assign equal_ports = x == y;
assign relation = (u == v) && (p==q || (u[41:36]==38 && u[35:33]!=1));
endmodule
"""


def check(text,claim):
    script='read_verilog -sv check.sv; prep -top compare -flatten; opt_clean; sat '+claim
    with TemporaryDirectory() as tmp:
        (Path(tmp)/'check.sv').write_text(text)
        code,log,seconds=yosys(tmp,script)
    result=re.findall(r'SAT proof finished - .*? (SUCCESS|FAIL)!',log)
    require(not code and len(result)==1,'Unresolved induction query')
    return dict(claim=claim,source=pin(text),proven=result[0]=='SUCCESS',seconds=seconds)


def proof():
    old=interval.parent()
    with gzip.open(REPORT/'interval.ndjson.gz') as f:
        arms={d['run']:d for d in map(json.loads,f)}
    def generated(arm):
        r,=[x for x in arms['interval-712-'+arm]['result']['rows'] if x['id']=='swd/33/36/inferred']
        return interval.render('swd',33,r['text'].strip(),old)
    ref=generated('mixed')
    other=generated('explicit')
    require(ref.count("offset <= 6'd36")==2 and other==ref.replace("offset <= 6'd36","offset <= 6'd37",1),
            'Expected the real pair')
    step='-seq 2 -set-at 1 relation 1 -prove-skip 1 -prove relation 1'
    unit=pair(ref,other)
    records=[check(unit,'-seq 2 -set-at 1 rst 1 -prove-skip 1 -prove relation 1'),
             check(unit,step),check(unit,'-set relation 1 -prove equal_ports 1 -seq 1'),
             check(pair(ref,ref.replace("offset <= 6'd36","offset <= 6'd35",1)),step)]
    require([r['proven'] for r in records]==[True,True,True,False],'Failed equivalence or negative')
    return records


if __name__=='__main__':
    rows=proof()
    print([(r['proven'],r['seconds']) for r in rows])
    save(REPORT/'parity-relation.ndjson.gz',rows)

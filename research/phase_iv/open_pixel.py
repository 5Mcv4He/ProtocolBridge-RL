"""Exercise an equivalent standalone link without a commercial environment."""
import argparse
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from research.phase_ii.audit import require


def check(prefix=None):
    src=Path(__file__).with_name('pixel_link.sv').read_text()+"""
module open_link;
 reg [23:0] data;
 reg [5:0] control;
 wire [23:0] out;
 wire [5:0] echoed;
 integer i;
 pixel_link link(control[5],control[4],control[3],control[2],control[1],control[0],data,
                 echoed[5],echoed[4],echoed[3],echoed[2],echoed[1],echoed[0],out);
 initial begin
   for(i=0;i<1024;i=i+1) begin
     control=i; data=i*39107; #1;
     $display("STEP %0d %h %h",i,echoed,out);
   end
 end
endmodule
"""
    with TemporaryDirectory() as tmp:
        d=Path(tmp)
        (d/'test.sv').write_text(src)
        env=dict(PATH=os.defpath,TMPDIR=tmp)
        tools=prefix.resolve() if prefix else None
        lib=tools/'lib/ivl' if tools else None
        cc=[tools/'bin/iverilog','-B',lib] if tools else ['iverilog']
        sim=[tools/'bin/vvp','-M',lib] if tools else ['vvp']
        subprocess.run(cc+['-g2012','-o','unit','test.sv'],env=env,cwd=d,check=True,timeout=10)
        records=set()
        for mask in [0,1,32768,65536,8388608]:
            out=subprocess.check_output(sim+['unit',f'+MASK={mask:x}'],env=env,cwd=d,timeout=10)
            rows=re.findall(r'^STEP (\d+) (\w+) (\w+)$',out.decode(),re.M)
            require(len(rows)==1024,'Incomplete sample')
            for i,(k,e,q) in enumerate(rows):
                require(int(k)==i and int(e,16)==i%64 and int(q,16)==((i*39107%2**24)^(mask if i&8 else 0)),'Crossover mismatch')
            records.add(mask)
        return 1024*len(records)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix',type=Path)
    print(check(parser.parse_args().prefix))
